"""The tables that sync. Imported by the sync router, so registration always happens."""

from app.modules.notes.models import PersonalNote
from app.modules.notes.schemas import NoteFields
from app.modules.profiles.models import PatientProfile
from app.modules.profiles.schemas import ProfileFields
from app.modules.sync.registry import SyncPolicy, register_syncable

register_syncable(
    PatientProfile,
    SyncPolicy.PATIENT_EDITABLE,
    ProfileFields,
    lambda user: PatientProfile.owner_id == user.id,
    audit_entity="patient_profile",
    singleton=True,
    new_row=lambda user: {"user_id": user.id},
)
register_syncable(
    PersonalNote,
    SyncPolicy.PATIENT_EDITABLE,
    NoteFields,
    lambda user: PersonalNote.owner_id == user.id,
    audit_entity="personal_note",
)
