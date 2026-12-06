"""Which stored value wins when an official-page confirmation and a listing disagree (004 FR-VERIFY-10, audit S-09).

Thin glue around the UNCHANGED policy function `conflict_resolution.resolve_conflict` (official, then recent, then reliable,
else `conflicting`). A stored value counts as `official` only when it came from a confirmation: its `scholarship_fields` row is
`verified` and carries its grounded evidence snippet. Nothing here decides anything itself and no model is involved."""

from datetime import date, datetime

from app.services.conflict_resolution import ConflictResolution, SourceValue, resolve_conflict

__all__ = ["came_from_confirmation", "resolve_confirmed_vs_stored", "listing_loses_to_confirmed"]


def came_from_confirmation(field_row) -> bool:
    """True when `field_row` (a `scholarship_fields` row or None) holds a value an official page confirmed."""
    return bool(field_row is not None and field_row.confidence == "verified" and (field_row.evidence_snippet or "").strip())


def _text(value) -> str | None:
    if value is None:
        return None
    return value.isoformat() if isinstance(value, date) else str(getattr(value, "value", value))


def resolve_confirmed_vs_stored(
    *, stored_value, stored_official: bool, stored_at: datetime, new_value, new_at: datetime, source_id: str
) -> ConflictResolution | None:
    """The policy's verdict when a freshly confirmed (official) value meets a stored one; None when they do not disagree."""
    stored, new = _text(stored_value), _text(new_value)
    if stored is None or new is None or stored == new:
        return None
    return resolve_conflict(
        [
            SourceValue(source_id="existing", value=stored, is_official=stored_official, retrieved_at=stored_at,
                        reliability="high" if stored_official else "medium"),
            SourceValue(source_id=source_id, value=new, is_official=True, retrieved_at=new_at, reliability="high"),
        ]
    )


def listing_loses_to_confirmed(*, stored_value, stored_at: datetime, listing_value, listing_at: datetime) -> bool:
    """A listing value against a value an official page confirmed: True when the policy keeps the stored one."""
    stored, listing = _text(stored_value), _text(listing_value)
    if stored is None or listing is None or stored == listing:
        return False
    resolution = resolve_conflict(
        [
            SourceValue(source_id="existing", value=stored, is_official=True, retrieved_at=stored_at, reliability="high"),
            SourceValue(source_id="listing", value=listing, is_official=False, retrieved_at=listing_at, reliability="medium"),
        ]
    )
    return resolution.winning_source_id == "existing"
