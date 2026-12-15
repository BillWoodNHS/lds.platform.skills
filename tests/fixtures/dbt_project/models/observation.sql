-- Conformed observations: one row per observation, deleted records dropped.
select
    observation_id,
    sk_patient_id,
    snomed_code,
    clinical_date
from {{ ref('observation_synthetic') }}
where not is_deleted
