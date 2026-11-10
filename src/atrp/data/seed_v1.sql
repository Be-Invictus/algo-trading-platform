-- Seed data for schema version 1 (docs/database_design.md §4 "Seed data").
-- Run by atrp.data.db.init_db() in the same transaction as schema.sql.
--
-- data_source: only the price source is seeded. The constituent-list source (M1b) and the
-- calendar source (D35, undecided) are inserted when they are chosen, so no provenance is invented.
--
-- anomaly_type: codes are from the design document; descriptions and severities are proposed
-- here (reference data, editable, not covered by the D33 triggers).
--   error   = the row/series is unusable as-is for that session
--   warning = needs review; may be legitimate
--   info    = expected, recorded for completeness

INSERT INTO data_source (name, kind, url, terms_note) VALUES
    ('Yahoo Finance via yfinance', 'price', 'https://finance.yahoo.com',
     'Unofficial access through the open-source yfinance library; subject to Yahoo''s terms of use. Research and education only.');

INSERT INTO anomaly_type (code, description, severity) VALUES
    ('DUPLICATE_SESSION',        'The same session date appears more than once',                                 'error'),
    ('MISSING_VALUE',            'A price or volume field is missing (NaN/NULL)',                                'error'),
    ('INVALID_OHLC',             'OHLC ordering violated (low > open/close or high < open/close)',              'error'),
    ('NONPOSITIVE_PRICE',        'A price field is zero or negative',                                            'error'),
    ('INVALID_VOLUME',           'Volume is negative or not a number',                                           'error'),
    ('ZERO_VOLUME',              'Volume is zero on a trading session',                                          'warning'),
    ('MISSING_EXPECTED_SESSION', 'A trading session in the calendar has no row',                                 'warning'),
    ('UNEXPECTED_SESSION',       'A row exists for a date that is not a trading session',                        'warning'),
    ('SPECIAL_SESSION',          'Special session (e.g. Muhurat trading) recorded as such',                      'info'),
    ('FREQUENCY_MISMATCH',       'Rows are not at the requested bar interval',                                   'error'),
    ('TICKER_FORMAT',            'Ticker does not follow the expected Yahoo format',                             'error'),
    ('TIMEZONE_INCONSISTENT',    'Timestamps or session dates are inconsistent with Asia/Kolkata',              'error'),
    ('LARGE_UNEXPLAINED_JUMP',   'Absolute adjusted return above the threshold, not explained by a corporate action', 'warning');
