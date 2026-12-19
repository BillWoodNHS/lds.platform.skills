-- The model must return exactly the rows in seeds/expected/expected_observation.csv.
-- Any row in one and not the other is a failure.
with actual as (
    select observation_id, sk_patient_id, snomed_code, clinical_date, is_active from {{ ref('observation') }}
),

expected as (
    select observation_id, sk_patient_id, snomed_code, clinical_date, is_active from {{ ref('expected_observation') }}
),

missing as (select * from expected except select * from actual),

unexpected as (select * from actual except select * from expected)

select 'missing' as problem, * from missing
union all
select 'unexpected' as problem, * from unexpected
