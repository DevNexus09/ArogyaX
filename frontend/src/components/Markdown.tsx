import { clsx } from "clsx";
import { Fragment } from "react";

const bold = (line: string) =>
  line
    .split(/\*\*(.+?)\*\*/)
    .map((part, i) =>
      i % 2 ? <strong key={i}>{part}</strong> : <Fragment key={i}>{part}</Fragment>,
    );

/** Text, then its `<!-- src: … -->` notes as small tags (only reviewers ever get these). */
function Line({ text }: { text: string }) {
  const sources = [...text.matchAll(/<!--\s*(?:src:\s*)?(.*?)\s*-->/g)].map((m) => m[1]);
  return (
    <>
      <span>{bold(text.replace(/\s*<!--.*?-->/g, ""))}</span>
      {sources.map((source, i) => (
        <span
          key={i}
          className="ml-2 inline-block rounded-full border border-line px-2 text-xs text-muted"
        >
          {source}
        </span>
      ))}
    </>
  );
}

/** Our content uses only "## " headings, paragraphs, "- " bullets, **bold** and source notes. */
export function Markdown({
  body,
  lang,
  className,
}: {
  body: string;
  lang: string;
  className?: string;
}) {
  return (
    <div lang={lang} className={clsx("flex flex-col gap-1", className)}>
      {body
        .split("\n")
        .filter((line) => line.trim())
        .map((line, i) => {
          if (line.startsWith("## ")) {
            return (
              <h3 key={i} className="mt-3 font-semibold">
                {line.slice(3)}
              </h3>
            );
          }
          return line.startsWith("- ") ? (
            <p
              key={i}
              className="pl-4 before:-ml-4 before:inline-block before:w-4 before:content-['•']"
            >
              <Line text={line.slice(2)} />
            </p>
          ) : (
            <p key={i}>
              <Line text={line} />
            </p>
          );
        })}
    </div>
  );
}
