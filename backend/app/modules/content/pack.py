"""Build and publish the content pack that devices download. Approved items only."""

import asyncio
import hashlib
import json
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.base import utcnow
from app.modules.audit import service as audit_service
from app.modules.content.hashing import ContentError, references
from app.modules.content.models import ContentItemType, ContentPack, ContentPackStatus
from app.modules.content.service import ReviewStatus, current_items, review_status

# shortcut: 350 tokens counted as 3 characters each (high for both languages), because the embedding
# model is not chosen yet; count with its real tokenizer once it is.
MAX_CHUNK_CHARS = 350 * 3


@dataclass(frozen=True)
class BuiltPack:
    data: dict[str, Any]
    item_count: int
    left_out: list[str]  # "type:key" of items without an approval


def split_sections(key: str, markdown: str) -> list[tuple[str, str]]:
    """(heading, text) per section, without the <!-- src --> notes meant for the reviewer."""
    text = re.sub(r"[ \t]*<!--.*?-->", "", markdown, flags=re.DOTALL)
    before, *parts = re.split(r"^##[ \t]+(.+?)[ \t]*$", text, flags=re.MULTILINE)
    if before.strip():
        raise ContentError(f"{key}: text before the first ## heading would be lost")
    sections = [(h, body.strip()) for h, body in zip(parts[::2], parts[1::2], strict=True)]
    for heading, body in sections:
        # Not split automatically: a list cut from its "Do not:" line would say the opposite.
        if len(body) > MAX_CHUNK_CHARS:
            raise ContentError(
                f"{key}: section {heading!r} has {len(body)} characters, the limit is "
                f"{MAX_CHUNK_CHARS}; shorten it or add a ## heading"
            )
    return sections


async def build_pack(session: AsyncSession, version: str, built_at: datetime) -> BuiltPack:
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ContentError(f"{version!r} is not a version like X.Y.Z")
    approved: dict[ContentItemType, dict[str, dict[str, Any]]] = defaultdict(dict)
    left_out = []
    # Consent texts are served by /consents, not from the pack.
    rows = [r for r in await current_items(session) if r[0].item_type != "consent_text"]
    for item, content, decision in rows:
        if review_status(decision) == ReviewStatus.APPROVED:
            approved[item.item_type][item.item_key] = content.body
        else:
            left_out.append(f"{item.item_type.value}:{item.item_key}")
    if not approved:
        raise ContentError("nothing is approved: there is nothing to pack")

    symptoms = approved[ContentItemType.SYMPTOM]
    rules = approved[ContentItemType.SAFETY_RULE]
    dangling = [
        f"{key} needs {kind}:{ref}"
        for type_ in (ContentItemType.SAFETY_RULE, ContentItemType.WORKFLOW)
        for key, body in approved[type_].items()
        for kind, ref in sorted(set(references(type_, body)))
        if ref not in approved[ContentItemType(kind)]
    ]
    if dangling:
        raise ContentError("not approved, but used by approved items:\n" + "\n".join(dangling))

    chunks = []
    for key, body in approved[ContentItemType.GUIDANCE].items():
        meta, lang = body["frontmatter"], body["lang"]
        for index, (heading, text) in enumerate(split_sections(key, body["markdown"])):
            chunks.append(
                {
                    "id": f"{meta['slug']}:{lang}:{index}",
                    "slug": meta["slug"],
                    "lang": lang,
                    "section": heading,
                    "text": text,
                    "symptom_codes": [c for c in meta["symptom_codes"] if c in symptoms],
                    "red_flag_rule_ids": [r for r in meta["red_flag_rule_ids"] if r in rules],
                    "source_names": [s["name"] for s in meta["sources"]],
                }
            )
    slugs = {chunk["slug"] for chunk in chunks}
    topics = {code: [s for s in body["topics"] if s in slugs] for code, body in symptoms.items()}
    data = {
        "version": version,
        "built_at": built_at.isoformat(),
        "ontology": list(symptoms.values()),
        "safety_rules": list(rules.values()),
        "workflows": list(approved[ContentItemType.WORKFLOW].values()),
        "templates": list(approved[ContentItemType.TEMPLATE].values()),
        "guidance_chunks": chunks,
        "topic_map": {code: found for code, found in topics.items() if found},
    }
    return BuiltPack(data, len(rows) - len(left_out), left_out)


async def write_pack(session: AsyncSession, version: str, out: Path) -> tuple[Path, BuiltPack]:
    """content-pack-X.Y.Z.json, and a .sha256 file that `shasum -a 256 -c` can check."""
    built = await build_pack(session, version, utcnow())
    data = json.dumps(built.data, ensure_ascii=False, separators=(",", ":")).encode()
    path = out / f"content-pack-{version}.json"

    def write() -> None:
        out.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        digest = hashlib.sha256(data).hexdigest()
        path.with_suffix(".json.sha256").write_text(f"{digest}  {path.name}\n", "utf-8")

    await asyncio.to_thread(write)
    return path, built


def upload(name: str, data: bytes) -> str:
    """Put the file in the Hugging Face models repo; returns a URL pinned to this upload."""
    from huggingface_hub import HfApi, hf_hub_url  # only the CLI needs it: keep it out of the API

    settings = get_settings()
    token, repo = settings.hf_token.get_secret_value(), settings.hf_models_repo
    if not token or not repo:
        raise ContentError("set HF_TOKEN and HF_MODELS_REPO in .env first")
    path = f"content-packs/{name}"
    commit = HfApi(token=token).upload_file(
        path_or_fileobj=data, path_in_repo=path, repo_id=repo, commit_message=f"Add {name}"
    )
    return hf_hub_url(repo, path, revision=commit.oid)


async def publish_pack(session: AsyncSession, file: Path) -> ContentPack:
    raw = await asyncio.to_thread(file.read_bytes)
    try:
        data = json.loads(raw)
        version, built_at = str(data["version"]), datetime.fromisoformat(data["built_at"])
    except (ValueError, KeyError, TypeError) as exc:
        raise ContentError(f"{file.name} is not a content pack") from exc
    if await session.scalar(select(ContentPack.id).where(ContentPack.version == version)):
        raise ContentError(f"{version} is already published: build a new version")
    # The file could be edited, or older than a doctor's last decision: rebuild and compare.
    built = await build_pack(session, version, built_at)
    if built.data != data:
        raise ContentError(f"{file.name} does not match the approved content: build it again")

    url = await asyncio.to_thread(upload, f"content-pack-{version}.json", raw)
    pack = ContentPack(
        version=version,
        sha256=hashlib.sha256(raw).hexdigest(),
        size=len(raw),
        url=url,
        item_count=built.item_count,
        built_at=built_at,
        published_at=utcnow(),
        status=ContentPackStatus.PUBLISHED,
    )
    session.add(pack)
    await session.flush()
    await audit_service.record_audit(
        session, None, "content_pack.publish", "content_pack", pack.id, meta={"version": version}
    )
    await session.commit()
    return pack
