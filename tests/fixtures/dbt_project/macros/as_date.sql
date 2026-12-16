{#- A column as a date, on any engine. Returns an expression without an alias, so the model
    names the column (standards: macro-expressions). Engine-specific SQL lives here, not in
    models (standards: engine-neutral-models). -#}
{% macro as_date(column) -%}
    {{ return(adapter.dispatch('as_date', 'lds_fixture')(column)) }}
{%- endmacro %}

{% macro default__as_date(column) -%}
    cast({{ column }} as date)
{%- endmacro %}

{% macro snowflake__as_date(column) -%}
    to_date({{ column }})
{%- endmacro %}
