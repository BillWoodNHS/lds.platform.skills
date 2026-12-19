-- The model must return exactly the rows in seeds/expected/expected_observation.csv.
-- Any row in one and not the other is a failure. `except` ignores duplicates, so the
-- row counts must match as well: that catches a fan-out or a lost row.
with actual as (
    select observation_id, sk_patient_id, snomed_code, clinical_date, is_active from {{ ref('observation') }}
),

expected as (
    select observation_id, sk_patient_id, snomed_code, clinical_date, is_active from {{ ref('expected_observation') }}
),

missing as (select * from expected except select * from actual),

unexpected as (select * from actual except select * from expected),

row_counts as (
    select
        (select count(*) from actual) as actual_rows,
        (select count(*) from expected) as expected_rows
)

select 'missing' as problem, * from missing
union all
select 'unexpected' as problem, * from unexpected
union all
select
    'row count: model ' || cast(actual_rows as varchar(20))
    || ', expected ' || cast(expected_rows as varchar(20)) as problem,
    null as observation_id,
    null as sk_patient_id,
    null as snomed_code,
    null as clinical_date,
    null as is_active
from row_counts
where actual_rows <> expected_rows
