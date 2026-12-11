"""The technical data of one project: always every datum of the catalog, in its order."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from backend.app.shared.domain.slope import slope_category
from backend.app.technical_data.domain.catalog import CATALOG, DataGroup, Source, definition_of
from backend.app.technical_data.domain.datum import TechnicalDatum
from backend.app.technical_data.domain.errors import InvalidDatumValue
from backend.app.technical_data.domain.values import normalize_value

SLOPE = "slope"
SLOPE_TYPE = "slopeType"


@dataclass(frozen=True)
class RefreshOutcome:
    sheet: TechnicalData
    # Queried values that were not written: they do not fit their field, or the field is manual.
    not_applied: tuple[str, ...]


@dataclass(frozen=True)
class TechnicalData:
    data: tuple[TechnicalDatum, ...]

    @classmethod
    def from_rows(cls, rows: Iterable[TechnicalDatum]) -> TechnicalData:
        """Stored rows over the blank catalog. Raises `UnknownDatum` for a row outside it."""
        stored = {row.field_id: row for row in rows}
        for field_id in stored:
            definition_of(field_id)
        return cls(
            tuple(
                stored.get(d.id) or TechnicalDatum(field_id=d.id, value="", source=d.source)
                for d in CATALOG
            )
        )

    def get(self, field_id: str) -> TechnicalDatum:
        definition_of(field_id)
        return next(d for d in self.data if d.field_id == field_id)

    # Editing or restoring the slope derives its type again (E5 · RGB-28).
    def edit(self, field_id: str, raw: object) -> TechnicalData:
        return self._following_slope(self._replacing(self.get(field_id).edit(raw)))

    def restore(self, field_id: str) -> TechnicalData:
        return self._following_slope(self._replacing(self.get(field_id).restore()))

    def verify(self, field_id: str) -> TechnicalData:
        return self._replacing(self.get(field_id).verify())

    def verify_all(self) -> TechnicalData:
        """Every datum with a value; blank ones have nothing to verify."""
        return TechnicalData(tuple(d.verify() if d.value else d for d in self.data))

    def refresh(self, queried: Mapping[str, str]) -> RefreshOutcome:
        """'Query again'. Edited data keep the person's value, manual (planning) data are never
        touched, and data the query does not return stay as they are. When the terrain answers,
        the slope type is derived from the slope the sheet keeps."""
        for field_id in queried:
            definition_of(field_id)
        refreshed: list[TechnicalDatum] = []
        not_applied: list[str] = []
        for datum in self.data:
            if datum.field_id not in queried:
                refreshed.append(datum)
                continue
            definition = definition_of(datum.field_id)
            try:
                if definition.group is DataGroup.PLANNING:
                    raise InvalidDatumValue("Un dato manual no se consulta.")
                value = normalize_value(definition, queried[datum.field_id])
            except InvalidDatumValue:
                not_applied.append(datum.field_id)
                refreshed.append(datum)
                continue
            refreshed.append(datum.refreshed(value))
        sheet = TechnicalData(tuple(refreshed))
        if SLOPE in queried or SLOPE_TYPE in queried:
            # The queried type answers the queried slope, but the slope kept may be a person's.
            sheet = sheet._with_derived_slope_type()
        return RefreshOutcome(sheet, tuple(not_applied))

    def changes_since(self, previous: TechnicalData) -> tuple[TechnicalDatum, ...]:
        return tuple(d for d, before in zip(self.data, previous.data, strict=True) if d != before)

    def _following_slope(self, changed: TechnicalData) -> TechnicalData:
        """`changed` with its slope type derived again when its slope differs from ours."""
        if changed.get(SLOPE).value == self.get(SLOPE).value:
            return changed
        return changed._with_derived_slope_type()

    def _with_derived_slope_type(self) -> TechnicalData:
        """The slope type is calculated from the slope (the terrain rule), unless a person
        chose it: edited, or typed in by hand. A blank slope derives nothing."""
        slope = self.get(SLOPE).value
        slope_type = self.get(SLOPE_TYPE)
        chosen = slope_type.edited or (slope_type.source is Source.MANUAL and slope_type.value)
        if not slope or chosen:
            return self
        category = slope_category(float(slope.replace(",", ".")))
        return self._replacing(slope_type.refreshed(category))

    def _replacing(self, new: TechnicalDatum) -> TechnicalData:
        return TechnicalData(tuple(new if d.field_id == new.field_id else d for d in self.data))
