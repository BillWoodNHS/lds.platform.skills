-- Conformed observations: one row per observation, deleted records dropped.
-- is_active: the patient has an observation dated after is_active_reference_date minus
-- is_active_lookback_months, up to and including the reference date, so exactly that many
-- months (synthetic rule; both are vars in dbt_project.yml).
{%- set reference_date = "cast('" ~ var('is_active_reference_date') ~ "' as date)" %}
{%- set window_start = dbt.dateadd('month', -1 * var('is_active_lookback_months'), reference_date) %}
select
    observation_id,
    sk_patient_id,
    snomed_code,
    {{ as_date('clinical_date') }} as clinical_date,
    max(
        case
            when
                {{ as_date('clinical_date') }} > {{ window_start }}
                and {{ as_date('clinical_date') }} <= {{ reference_date }}
                then 1
            else 0
        end
    ) over (partition by sk_patient_id) = 1 as is_active
from {{ ref('observation_synthetic') }}
where not is_deleted
