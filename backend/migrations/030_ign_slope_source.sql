-- RGB-26 close-out: the slope now comes from the IGN relief (MDT 5 m), with its own origin
-- `ign`. Existing rows (including old `calculated` slopes) are left untouched.
ALTER TABLE technical_data DROP CONSTRAINT technical_data_source_check;
ALTER TABLE technical_data ADD CONSTRAINT technical_data_source_check CHECK (
    source IN (
        'catastro', 'inspire', 'open_meteo', 'calculated', 'ign', 'cte', 'ncse', 'pvgis', 'manual'
    )
);
