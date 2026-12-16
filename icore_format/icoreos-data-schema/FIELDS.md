# Field reference

Generated from `tools/spec.py` (spec 1.0.0). Do not edit by hand.

**Req** ✔ = the column must have a value in every row. Every listed column must appear in the header even when empty.
**Key**: PK = primary key (unique in the file); FK → `x.csv` = must equal a `source_id` in that file; unique = no two rows share it.

## `data/locations.csv`

Each physical office. Everything else is placed in one of these.

Lands in: `locations`

Primary key: `source_id`

| Column | Key | Type | Req | Notes | iCoreOS column |
|---|---|---|---|---|---|
| `source_id` | PK | id | ✔ | Office ID in the source system (≤64 characters). | `locations.pms_clinic_id` |
| `name` |  | string (≤128) | ✔ | Office name as patients see it. | `locations.name` |
| `timezone` |  | timezone | ✔ | Office timezone. Used to read every wall-clock datetime for this office. | `locations.timezone` |
| `address_line1` |  | string (≤255) |  |  | `locations.address_line1` |
| `address_line2` |  | string (≤255) |  |  | `locations.address_line2` |
| `city` |  | string (≤128) |  |  | `locations.city` |
| `state` |  | state |  |  | `locations.state` |
| `zip` |  | zip |  |  | `locations.zip` |
| `phone` |  | phone |  |  | `locations.phone` |
| `fax` |  | phone |  |  | `locations.fax` |
| `email` |  | email |  |  | `locations.email` |
| `npi` |  | string (≤10) |  | Type 2 (group) NPI, 10 digits. | `locations.npi` |
| `tax_id` |  | string (≤16) |  | TIN/EIN as billed. | `locations.tax_id` |
| `taxonomy_code` |  | string (≤10) |  |  | `locations.taxonomy_code` |
| `archived` |  | bool |  | `true` if the office is closed. | `locations.archived_at` |

## `data/providers.csv`

Dentists, hygienists, assistants and billing entities. Every appointment, procedure and note author points here.

Lands in: `providers`

Primary key: `source_id`

| Column | Key | Type | Req | Notes | iCoreOS column |
|---|---|---|---|---|---|
| `source_id` | PK | id | ✔ | Provider ID or code in the source system. | `providers.source_id` |
| `first_name` |  | string (≤128) | ✔ |  | `providers.first_name` |
| `middle_name` |  | string (≤128) |  |  | `providers.middle_name` |
| `last_name` |  | string (≤128) | ✔ |  | `providers.last_name` |
| `role` |  | enum: `dentist_owner`, `dentist`, `hygienist`, `assistant` | ✔ |  | `providers.role` |
| `kind` |  | enum: `clinician`, `billing_entity`, `non_clinical_staff` |  | Default `clinician`. Use `billing_entity` for a pay-to/billing-only provider and `non_clinical_staff` for front-desk users who own rows. | `providers.kind` |
| `specialty` |  | enum: `general`, `endodontics`, `periodontics`, `prosthodontics`, `oral_surgery`, `orthodontics`, `pediatric`, `other`, `unknown` |  | Default `general`. | `providers.specialty` |
| `npi` |  | string (≤10) |  | Type 1 (individual) NPI, 10 digits. | `providers.npi` |
| `dea` |  | string (≤12) |  |  | `providers.dea` |
| `state_license` |  | string (≤64) |  | License number. | `providers.state_license` |
| `license_state` |  | state |  |  | `providers.license_state` |
| `email` |  | email |  |  | `providers.email` |
| `color` |  | string (≤32) |  | Schedule colour, `#RRGGBB`. | `providers.color` |
| `billing_provider_source_id` | FK → `providers.csv` | ref → `providers.csv` |  | Provider (in this file) that claims bill under. | `providers.default_billing_provider_id` |
| `location_source_ids` | FK (list) → `locations.csv` | string |  | Offices this provider works at, `\|`-separated `locations.source_id`s. | `provider_locations` |
| `archived` |  | bool |  | `true` if no longer at the practice. | `providers.archived_at` |

## `data/operatories.csv` (optional file)

Chairs / rooms that appointments are booked into.

Lands in: `operatories`

Primary key: `source_id`

| Column | Key | Type | Req | Notes | iCoreOS column |
|---|---|---|---|---|---|
| `source_id` | PK | id | ✔ |  | `operatories.source_id` |
| `location_source_id` | FK → `locations.csv` | ref → `locations.csv` | ✔ | Office the chair is in. | `operatories.location_id` |
| `name` |  | string (≤64) | ✔ |  | `operatories.name` |
| `abbreviation` |  | string (≤8) |  |  | `operatories.abbreviation` |
| `assigned_provider_source_id` | FK → `providers.csv` | ref → `providers.csv` |  | Default provider for the chair. | `operatories.assigned_provider_id` |
| `sort_order` |  | int |  | Left-to-right position on the schedule. | `operatories.sort_order` |
| `active` |  | bool |  | Default `true`. | `operatories.active` |

## `data/patients.csv`

One row per person, including guarantors and subscribers who are not patients themselves (`patient_status` = `non_patient`).

Lands in: `patients`

Primary key: `source_id`

| Column | Key | Type | Req | Notes | iCoreOS column |
|---|---|---|---|---|---|
| `source_id` | PK | id | ✔ | Patient ID in the source system. | `patients.source_id` |
| `chart_number` | unique | string (≤32) |  | Chart number staff search by. Unique if given. | `patients.chart_number` |
| `first_name` |  | string (≤128) | ✔ |  | `patients.first_name` |
| `middle_name` |  | string (≤128) |  |  | `patients.middle_name` |
| `last_name` |  | string (≤128) | ✔ |  | `patients.last_name` |
| `preferred_name` |  | string (≤128) |  |  | `patients.preferred_name` |
| `date_of_birth` |  | date |  | Strongly expected for every real patient. | `patients.date_of_birth` |
| `gender` |  | enum: `male`, `female`, `other`, `unknown` |  |  | `patients.gender` |
| `marital_status` |  | enum: `single`, `married`, `divorced`, `widowed`, `separated`, `other`, `unknown` |  |  | `patients.marital_status` |
| `patient_status` |  | enum: `active`, `inactive`, `prospect`, `non_patient`, `deceased`, `archived` |  | Default `active`. | `patients.patient_status` |
| `email` |  | email |  |  | `patients.email` |
| `phone_mobile` |  | phone |  |  | `patients.phones / patient_phones` |
| `phone_home` |  | phone |  |  | `patients.phones / patient_phones` |
| `phone_work` |  | phone |  |  | `patients.phones / patient_phones` |
| `address_line1` |  | string (≤255) |  |  | `patients.address_line1` |
| `address_line2` |  | string (≤255) |  |  | `patients.address_line2` |
| `city` |  | string (≤128) |  |  | `patients.city` |
| `state` |  | state |  |  | `patients.state` |
| `zip` |  | zip |  |  | `patients.zip` |
| `preferred_language` |  | enum: `english`, `spanish`, `vietnamese`, `mandarin`, `punjabi`, `hindi`, `arabic`, `russian`, `tagalog`, `korean`, `portuguese` |  | Default `english`. | `patients.preferred_language` |
| `preferred_channel` |  | enum: `sms`, `email`, `phone` |  |  | `patients.preferred_channel` |
| `do_not_text` |  | bool |  |  | `patients.do_not_text` |
| `do_not_call` |  | bool |  |  | `patients.do_not_call` |
| `do_not_email` |  | bool |  |  | `patients.do_not_email` |
| `primary_location_source_id` | FK → `locations.csv` | ref → `locations.csv` |  | Home office. | `patient_locations` |
| `preferred_provider_source_id` | FK → `providers.csv` | ref → `providers.csv` |  | Primary dentist. | `patients.preferred_provider_id` |
| `preferred_hygienist_source_id` | FK → `providers.csv` | ref → `providers.csv` |  |  | `patient_provider_preferences` |
| `guarantor_source_id` | FK → `patients.csv` | ref → `patients.csv` |  | Person responsible for the bill. Blank or own `source_id` = self. | `patients.guarantor_patient_id` |
| `guarantor_relationship` |  | enum: `self`, `spouse`, `child`, `other` |  | Patient's relationship to the guarantor. | `patients.guarantor_relationship_type` |
| `referral_source` |  | string (≤255) |  |  | `patients.referral_source` |
| `emergency_contact_name` |  | string (≤128) |  |  | `patients.emergency_contact_name` |
| `emergency_contact_relation` |  | string (≤64) |  |  | `patients.emergency_contact_relation` |
| `emergency_contact_phone` |  | phone |  |  | `patients.emergency_contact_phone` |
| `primary_physician_name` |  | string (≤128) |  |  | `patients.primary_physician_name` |
| `primary_physician_phone` |  | phone |  |  | `patients.primary_physician_phone` |
| `pharmacy_name` |  | string (≤128) |  |  | `patients.pharmacy_name` |
| `pharmacy_phone` |  | phone |  |  | `patients.pharmacy_phone` |
| `ssn` |  | string (≤9) |  | 9 digits, no dashes. Stored encrypted; only the last 4 are shown. Leave blank unless the practice needs it. | `patients.ssn_encrypted / ssn_last4` |
| `first_visit_date` |  | date |  |  | `patients.created_at` |
| `notes` |  | string (≤65535) |  | General patient note. | `patients.notes` |

## `data/patient_guardians.csv` (optional file)

Parents/guardians who may act for a dependent (portal, consent). Both people must be in patients.csv.

Lands in: `patient_guardians`

Primary key: `guardian_source_id`, `dependent_source_id`

| Column | Key | Type | Req | Notes | iCoreOS column |
|---|---|---|---|---|---|
| `guardian_source_id` | PK, FK → `patients.csv` | ref → `patients.csv` | ✔ |  | `patient_guardians.guardian_patient_id` |
| `dependent_source_id` | PK, FK → `patients.csv` | ref → `patients.csv` | ✔ |  | `patient_guardians.dependent_patient_id` |
| `access_type` |  | enum: `full`, `view_only` |  | Default `full`. | `patient_guardians.access_type` |
| `is_emergency_contact` |  | bool |  |  | `patient_guardians.is_emergency_contact` |

## `data/payers.csv` (optional file)

Insurance carriers. Required if insurance_plans.csv or insurance_policies.csv is present.

Lands in: `payers`

Primary key: `source_id`

| Column | Key | Type | Req | Notes | iCoreOS column |
|---|---|---|---|---|---|
| `source_id` | PK | id | ✔ | Carrier ID in the source system. | `payers.source_id` |
| `name` |  | string (≤128) | ✔ |  | `payers.name` |
| `edi_payer_id` |  | string (≤20) |  | Electronic payer ID (e.g. `CDCA1`). Needed for e-claims. | `payers.edi_payer_id` |
| `payer_type` |  | enum: `dental`, `medical` |  | Default `dental`. | `payers.payer_type` |
| `phone` |  | phone |  |  | `payers.phone` |
| `claim_submission_address` |  | string (≤255) |  | Paper-claims mailing address, one line. | `payers.claim_submission_address` |
| `website` |  | string (≤255) |  |  | `payers.website` |
| `timely_filing_days` |  | int |  |  | `payers.timely_filing_days` |
| `paper_only` |  | bool |  |  | `payers.paper_only` |

## `data/insurance_plans.csv` (optional file)

Employer/group plans (benefit templates). Many patients' policies share one plan.

Lands in: `insurance_plans`

Primary key: `source_id`

| Column | Key | Type | Req | Notes | iCoreOS column |
|---|---|---|---|---|---|
| `source_id` | PK | id | ✔ |  | `insurance_plans.source_id` |
| `payer_source_id` | FK → `payers.csv` | ref → `payers.csv` | ✔ |  | `insurance_plans.payer_id` |
| `name` |  | string (≤200) | ✔ | Plan name (often the employer). | `insurance_plans.name` |
| `plan_type` |  | enum: `ppo`, `dhmo`, `epo`, `indemnity`, `discount`, `medicaid`, `medicare`, `tricare`, `self_pay`, `other`, `unknown` |  | Default `unknown`. | `insurance_plans.plan_type` |
| `group_number` |  | string (≤64) |  |  | `insurance_plans.group_number` |
| `employer_name` |  | string (≤255) |  |  | `insurance_plans.employer_name` |
| `fee_schedule_name` |  | string (≤64) |  | Must match a `schedule_name` in fee_schedules.csv. | `insurance_plans.fee_schedule_name` |
| `annual_max` |  | money |  |  | `insurance_plans.annual_max` |
| `ortho_max` |  | money |  | Lifetime. | `insurance_plans.ortho_max` |
| `deductible` |  | money |  | Individual. | `insurance_plans.deductible` |
| `family_deductible` |  | money |  |  | `insurance_plans.family_deductible` |
| `coinsurance_preventive` |  | percent |  | % the plan pays. | `insurance_plans.coinsurance_preventive` |
| `coinsurance_basic` |  | percent |  |  | `insurance_plans.coinsurance_basic` |
| `coinsurance_major` |  | percent |  |  | `insurance_plans.coinsurance_major` |
| `benefit_renewal_month` |  | int |  | 1–12. 1 = calendar year. | `insurance_plans.benefit_renewal_month` |
| `note` |  | string (≤10000) |  |  | `insurance_plans.note` |

## `data/insurance_policies.csv` (optional file)

One row per patient per coverage (primary, secondary…).

Lands in: `insurance_policies`

Primary key: `source_id`

| Column | Key | Type | Req | Notes | iCoreOS column |
|---|---|---|---|---|---|
| `source_id` | PK | id | ✔ |  | `insurance_policies.source_id` |
| `patient_source_id` | FK → `patients.csv` | ref → `patients.csv` | ✔ | The covered patient. | `insurance_policies.patient_id` |
| `payer_source_id` | FK → `payers.csv` | ref → `payers.csv` | ✔ |  | `insurance_policies.payer_id` |
| `plan_source_id` | FK → `insurance_plans.csv` | ref → `insurance_plans.csv` |  |  | `insurance_policies.plan_id` |
| `rank` |  | enum: `primary`, `secondary`, `tertiary`, `alternate` | ✔ |  | `insurance_policies.rank` |
| `member_id` |  | string (≤256) |  | Subscriber ID on the card. | `insurance_policies.member_id` |
| `group_number` |  | string (≤256) |  |  | `insurance_policies.group_number` |
| `group_name` |  | string (≤255) |  |  | `insurance_policies.group_name` |
| `status` |  | enum: `active`, `pending`, `terminated`, `unknown` |  | Default `active` when there is no termination date. | `insurance_policies.status` |
| `plan_type` |  | enum: `ppo`, `dhmo`, `epo`, `indemnity`, `discount`, `medicaid`, `medicare`, `tricare`, `self_pay`, `other`, `unknown` |  |  | `insurance_policies.plan_type` |
| `network_status` |  | enum: `in_network`, `out_of_network`, `unknown` |  |  | `insurance_policies.network_status` |
| `effective_date` |  | date |  |  | `insurance_policies.effective_date` |
| `termination_date` |  | date |  |  | `insurance_policies.termination_date` |
| `subscriber_relationship` |  | enum: `self`, `spouse`, `child`, `other` | ✔ | Patient's relationship to the subscriber. | `insurance_policies.subscriber_relationship` |
| `subscriber_source_id` | FK → `patients.csv` | ref → `patients.csv` |  | Subscriber's row in patients.csv. Required unless relationship is `self` or the subscriber name/DOB columns are filled. | `insurance_policies.subscriber_patient_id` |
| `subscriber_first_name` |  | string (≤120) |  | Only when the subscriber is not in patients.csv. | `insurance_policies.subscriber_first_name` |
| `subscriber_last_name` |  | string (≤120) |  |  | `insurance_policies.subscriber_last_name` |
| `subscriber_dob` |  | date |  |  | `insurance_policies.subscriber_dob` |
| `subscriber_gender` |  | enum: `male`, `female`, `other`, `unknown` |  |  | `insurance_policies.subscriber_gender` |
| `cob_type` |  | enum: `standard`, `non_duplication`, `carve_out` |  | Default `standard`. | `insurance_policies.cob_type` |
| `annual_max` |  | money |  | Overrides the plan's. | `insurance_policies.annual_max` |
| `annual_max_used` |  | money |  | Used this benefit year at cut-over. | `insurance_policies.annual_max_used` |
| `deductible` |  | money |  |  | `insurance_policies.deductible` |
| `deductible_met` |  | money |  | Met this benefit year at cut-over. | `insurance_policies.deductible_met` |
| `ortho_max` |  | money |  |  | `insurance_policies.ortho_max` |
| `ortho_max_used` |  | money |  |  | `insurance_policies.ortho_max_used` |
| `coinsurance_preventive` |  | percent |  |  | `insurance_policies.coinsurance_preventive` |
| `coinsurance_basic` |  | percent |  |  | `insurance_policies.coinsurance_basic` |
| `coinsurance_major` |  | percent |  |  | `insurance_policies.coinsurance_major` |
| `benefit_renewal_month` |  | int |  | 1–12. | `insurance_policies.benefit_renewal_month` |
| `fee_schedule_name` |  | string (≤64) |  |  | `insurance_policies.fee_schedule_name` |
| `assignment_of_benefits` |  | bool |  |  | `insurance_policies.assignment_of_benefits` |
| `release_info` |  | bool |  |  | `insurance_policies.release_info` |
| `plan_note` |  | string (≤10000) |  |  | `insurance_policies.plan_note` |

## `data/fee_schedules.csv` (optional file)

One row per schedule × procedure code (× office/provider when fees differ). Must include the office UCR schedule.

Lands in: `fee_schedules`

Primary key: `schedule_name`, `code`, `location_source_id`, `provider_source_id`

| Column | Key | Type | Req | Notes | iCoreOS column |
|---|---|---|---|---|---|
| `schedule_name` | PK | string (≤64) | ✔ | e.g. `UCR`, `Delta PPO`. Referenced by plans/policies. | `fee_schedules.schedule_name` |
| `network_type` |  | enum: `ucr`, `in_network`, `out_of_network`, `copay`, `fixed_benefit` | ✔ |  | `fee_schedules.network_type` |
| `code` | PK | code | ✔ |  | `fee_schedules.cdt_code` |
| `fee` |  | money | ✔ |  | `fee_schedules.fee` |
| `location_source_id` | PK, FK → `locations.csv` | ref → `locations.csv` |  | Only if this fee is for one office. | `fee_schedules.location_id` |
| `provider_source_id` | PK, FK → `providers.csv` | ref → `providers.csv` |  | Only if this fee is for one provider. | `fee_schedules.provider_id` |
| `description` |  | string (≤255) |  | Practice's description of the code. | `fee_schedules.custom_description` |
| `effective_from` |  | date |  |  | `fee_schedules.effective_from` |
| `effective_until` |  | date |  |  | `fee_schedules.effective_until` |

## `data/appointments.csv`

Past and future visits, plus schedule blocks (rows with no patient).

Lands in: `appointments`

Primary key: `source_id`

| Column | Key | Type | Req | Notes | iCoreOS column |
|---|---|---|---|---|---|
| `source_id` | PK | id | ✔ |  | `appointments.source_id` |
| `location_source_id` | FK → `locations.csv` | ref → `locations.csv` | ✔ |  | `appointments.location_id` |
| `patient_source_id` | FK → `patients.csv` | ref → `patients.csv` |  | Blank only for a schedule block (lunch, meeting). | `appointments.patient_id` |
| `provider_source_id` | FK → `providers.csv` | ref → `providers.csv` |  | Dentist or hygienist the visit is booked with. | `appointments.provider_id` |
| `hygienist_source_id` | FK → `providers.csv` | ref → `providers.csv` |  | Second provider (e.g. hygienist on a doctor visit). | `appointments.assistant_provider_id` |
| `operatory_source_id` | FK → `operatories.csv` | ref → `operatories.csv` |  |  | `appointments.operatory_id` |
| `start_at` |  | datetime | ✔ |  | `appointments.start_at` |
| `end_at` |  | datetime | ✔ | Must be after `start_at`. | `appointments.end_at` |
| `status` |  | enum: `scheduled`, `confirmed`, `checked_in`, `in_chair`, `completed`, `checked_out`, `cancelled`, `no_show`, `pending_reschedule`, `outcome_unknown`, `ready`, `financial_consult` | ✔ | Past visits whose outcome the source never recorded: `outcome_unknown` (not `no_show`). | `appointments.status` |
| `cancelled_at` |  | datetime |  |  | `appointments.cancelled_at` |
| `cancellation_reason` |  | string (≤500) |  |  | `appointments.cancellation_note` |
| `confirmed` |  | bool |  |  | `appointments.status (confirmed)` |
| `block_label` |  | string (≤65535) |  | Text for a schedule block (no patient). | `appointments.block_details` |
| `color` |  | string (≤7) |  | `#RRGGBB`. | `appointments.color_hex` |
| `notes` |  | string (≤65535) |  | Appointment note. | `appointments.notes` |
| `primary_policy_source_id` | FK → `insurance_policies.csv` | ref → `insurance_policies.csv` |  | Coverage billed for this visit. | `appointments.insurance_policy_id` |

## `data/procedures.csv`

Every procedure: completed work (history), planned/treatment-plan work, and work charted as existing. Completed procedures produce the charges in ledger_transactions.csv.

Lands in: `treatment_plan_items`

Primary key: `source_id`

| Column | Key | Type | Req | Notes | iCoreOS column |
|---|---|---|---|---|---|
| `source_id` | PK | id | ✔ |  | `treatment_plan_items.source_id` |
| `patient_source_id` | FK → `patients.csv` | ref → `patients.csv` | ✔ |  | `treatment_plan_items.patient_id` |
| `code` |  | code | ✔ |  | `treatment_plan_items.cdt_code` |
| `description` |  | string (≤255) |  |  | `treatment_plan_items.description` |
| `status` |  | enum: `proposed`, `presented`, `accepted`, `declined`, `deferred`, `scheduled`, `completed`, `voided` | ✔ | `completed` = done here. `proposed`/`accepted`/… = treatment plan. | `treatment_plan_items.status` |
| `provenance` |  | enum: `performed_here`, `pre_existing`, `legacy_unadjudicated` |  | `pre_existing` = work done elsewhere, charted only. Default `performed_here`. | `treatment_plan_items.provenance` |
| `fee` |  | money | ✔ | Office fee for this line. | `treatment_plan_items.fee` |
| `tooth` |  | tooth |  |  | `treatment_plan_items.tooth_number` |
| `teeth` |  | tooth_list |  | For multi-tooth work (bridges, quadrant SRP). | `treatment_plan_item_regions` |
| `surfaces` |  | enum_list: `whole`, `mesial`, `occlusal`, `distal`, `buccal`, `facial`, `lingual`, `incisal` |  |  | `treatment_plan_item_regions.surface` |
| `quadrant_or_arch` |  | string (≤8) |  | `UR`,`UL`,`LR`,`LL`,`U`,`L` when not tooth-specific. | `treatment_plan_items.od_tooth_range` |
| `provider_source_id` | FK → `providers.csv` | ref → `providers.csv` |  | Provider who did (or will do) the work. Required when `status` = `completed`. | `treatment_plan_items.provider_id` |
| `location_source_id` | FK → `locations.csv` | ref → `locations.csv` |  |  | `treatment_plan_items.location_id` |
| `appointment_source_id` | FK → `appointments.csv` | ref → `appointments.csv` |  | Visit it was done at / scheduled for. | `treatment_plan_items.completed_at_appointment_id / scheduled_at_appointment_id` |
| `service_date` |  | date |  | Date performed. Required when `status` = `completed`. | `treatment_plan_items.service_date` |
| `planned_date` |  | date |  | Date added to the treatment plan. | `treatment_plan_items.charted_at` |
| `phase` |  | int |  | Treatment-plan phase/visit number. | `treatment_plan_items.phase` |
| `priority` |  | int |  | Order within the phase. | `treatment_plan_items.sequence` |
| `insurance_estimate` |  | money |  | Primary estimate shown on the plan. | `treatment_plan_items.insurance_estimate` |
| `secondary_insurance_estimate` |  | money |  |  | `treatment_plan_items.secondary_insurance_estimate` |
| `patient_estimate` |  | money |  |  | `treatment_plan_items.patient_estimate` |
| `discount` |  | money |  |  | `treatment_plan_items.discount_amount` |
| `material` |  | enum: `gold`, `silver`, `white` |  |  | `treatment_plan_items.material` |
| `note` |  | string (≤65535) |  |  | `treatment_plan_items.note` |

## `data/claims.csv` (optional file)

Insurance claims (not pre-authorizations), with their current status.

Lands in: `claims`

Primary key: `source_id`

| Column | Key | Type | Req | Notes | iCoreOS column |
|---|---|---|---|---|---|
| `source_id` | PK | id | ✔ |  | `claims.source_id` |
| `patient_source_id` | FK → `patients.csv` | ref → `patients.csv` | ✔ |  | `claims.patient_id` |
| `policy_source_id` | FK → `insurance_policies.csv` | ref → `insurance_policies.csv` | ✔ | Coverage the claim was sent to. | `claims.insurance_policy_id` |
| `location_source_id` | FK → `locations.csv` | ref → `locations.csv` |  |  | `claims.location_id` |
| `status` |  | enum: `draft`, `waiting_to_send`, `submitted`, `in_review`, `on_hold`, `pending_primary`, `approved`, `paid`, `clearinghouse_accepted`, `clearinghouse_rejected`, `denied`, `appealed`, `resubmitted`, `closed`, `void`, `transmitting`, `partially_paid`, `no_pay`, `payer_no_record` | ✔ |  | `claims.status` |
| `service_date` |  | date | ✔ | First date of service. | `claims.service_date` |
| `submitted_at` |  | datetime |  |  | `claims.submitted_at` |
| `total_amount` |  | money | ✔ | Billed total; must equal the sum of its lines' `fee`. | `claims.total_amount` |
| `paid_amount` |  | money |  | Paid so far. | `claims.paid_amount` |
| `rendering_provider_source_id` | FK → `providers.csv` | ref → `providers.csv` |  |  | `claims.rendering_provider_id` |
| `billing_provider_source_id` | FK → `providers.csv` | ref → `providers.csv` |  |  | `claims.billing_provider_id` |
| `primary_claim_source_id` | FK → `claims.csv` | ref → `claims.csv` |  | For a secondary claim: the primary claim. | `claims.primary_claim_id` |
| `payer_claim_number` |  | string (≤64) |  | Payer's claim control number. | `claims.payer_claim_control_number` |
| `pms_claim_number` |  | string (≤64) |  | Claim number shown in the source system. | `claims.pms_claim_identifier` |
| `prior_authorization_number` |  | string (≤64) |  |  | `claims.prior_authorization_number` |
| `place_of_service` |  | string (≤2) |  | 2-digit POS code. Default `11`. | `claims.place_of_service` |
| `filing_code` |  | enum: `dental`, `medical`, `medicaid`, `other` |  |  | `claims.filing_code` |
| `narrative` |  | string (≤65535) |  |  | `claims.narrative` |
| `remarks` |  | string (≤400) |  |  | `claims.remarks` |
| `denial_reason` |  | string (≤65535) |  |  | `claims.denial_reason` |
| `closed_at` |  | datetime |  |  | `claims.closed_at` |

## `data/claim_procedures.csv` (optional file)

Lines of each claim, with the payer's adjudication when known.

Lands in: `claim_procedures`

Primary key: `source_id`

| Column | Key | Type | Req | Notes | iCoreOS column |
|---|---|---|---|---|---|
| `source_id` | PK | id | ✔ |  | `claim_procedures.source_id` |
| `claim_source_id` | FK → `claims.csv` | ref → `claims.csv` | ✔ |  | `claim_procedures.claim_id` |
| `procedure_source_id` | FK → `procedures.csv` | ref → `procedures.csv` |  | Procedure in procedures.csv this line bills. | `claim_procedures.treatment_plan_item_id` |
| `line_number` |  | int |  |  | `claim_procedures.sequence` |
| `code` |  | code | ✔ |  | `claim_procedures.code` |
| `description` |  | string (≤255) |  |  | `claim_procedures.description` |
| `service_date` |  | date |  |  | `claim_procedures.service_date` |
| `tooth` |  | tooth |  |  | `claim_procedures.tooth_number` |
| `surfaces` |  | enum_list: `whole`, `mesial`, `occlusal`, `distal`, `buccal`, `facial`, `lingual`, `incisal` |  |  | `claim_procedures.surface` |
| `provider_source_id` | FK → `providers.csv` | ref → `providers.csv` |  |  | `claim_procedures.provider_id` |
| `fee` |  | money | ✔ | Billed. | `claim_procedures.fee` |
| `insurance_estimate` |  | money |  |  | `claim_procedures.ins_estimate` |
| `allowed_amount` |  | money |  |  | `claim_procedures.allowed_amount` |
| `deductible` |  | money |  | Deductible applied by the payer. | `claim_procedures.deductible` |
| `insurance_paid` |  | money |  |  | `claim_procedures.insurance_pay` |
| `writeoff` |  | money |  |  | `claim_procedures.writeoff` |
| `patient_portion` |  | money |  |  | `claim_procedures.patient_responsibility` |
| `remarks` |  | string (≤65535) |  | Payer remark codes / text. | `claim_procedures.remarks` |

## `data/ledger_transactions.csv`

The patient ledger: charges, payments, adjustments, write-offs. For a balance-forward conversion, one `charge` (or `credit`) per guarantor with `is_opening_balance` = `true` is enough.

Lands in: `patient_transactions`

Primary key: `source_id`

| Column | Key | Type | Req | Notes | iCoreOS column |
|---|---|---|---|---|---|
| `source_id` | PK | id | ✔ |  | `patient_transactions.source_id` |
| `patient_source_id` | FK → `patients.csv` | ref → `patients.csv` | ✔ | Patient the line belongs to. | `patient_transactions.patient_id` |
| `kind` |  | enum: `charge`, `patient_payment`, `insurance_payment`, `adjustment_production`, `adjustment_collection`, `writeoff`, `refund`, `credit`, `transfer`, `deposit`, `unearned` | ✔ |  | `patient_transactions.kind` |
| `amount` |  | money (signed) | ✔ | SIGNED: `+` = patient owes more (charges), `−` = owes less (payments, write-offs, credits). | `patient_transactions.amount` |
| `posted_date` |  | date | ✔ | Day it was entered/posted. | `patient_transactions.posted_at` |
| `service_date` |  | date |  | Production day for charges. | `patient_transactions.production_day` |
| `procedure_source_id` | FK → `procedures.csv` | ref → `procedures.csv` |  | For a charge: the completed procedure. | `patient_transactions.treatment_plan_item_id` |
| `claim_source_id` | FK → `claims.csv` | ref → `claims.csv` |  | For an insurance payment / write-off. | `patient_transactions.claim_id` |
| `claim_procedure_source_id` | FK → `claim_procedures.csv` | ref → `claim_procedures.csv` |  |  | `patient_transactions.claim_procedure_id` |
| `appointment_source_id` | FK → `appointments.csv` | ref → `appointments.csv` |  |  | `patient_transactions.appointment_id` |
| `provider_source_id` | FK → `providers.csv` | ref → `providers.csv` |  | Provider credited with the production/collection. | `patient_transactions.provider_id` |
| `location_source_id` | FK → `locations.csv` | ref → `locations.csv` |  |  | `patient_transactions.location_id` |
| `payment_method` |  | enum: `cash`, `check`, `card`, `ach`, `eft`, `insurance`, `credit`, `other`, `carecredit`, `hfd`, `klarna`, `affirm`, `cherry`, `clerri`, `vyne_trellis`, `sunbit` |  | Expected for payments and refunds. | `patient_transactions.payment_method` |
| `insurance_payment_rank` |  | enum: `primary`, `secondary` |  | For insurance payments. | `patient_transactions.insurance_payment_rank` |
| `writeoff_reason` |  | enum: `ppo_contractual`, `courtesy`, `bad_debt`, `denial`, `financing_fee`, `short_pay`, `plan_non_billable`, `benefit_max_met`, `late_filing` |  | For write-offs. | `patient_transactions.writeoff_reason` |
| `reference` |  | string (≤128) |  | Check number, card last 4, EFT trace. | `patient_transactions.reference` |
| `payment_group_id` |  | string (≤128) |  | Same value on every line split from one payment / one insurance check. | `patient_transactions.payment_group_key` |
| `tooth` |  | tooth |  |  | `patient_transactions.tooth_number` |
| `description` |  | string (≤255) |  | Text shown on the ledger/statement. | `patient_transactions.description_override` |
| `note` |  | string (≤65535) |  |  | `patient_transactions.note` |
| `is_opening_balance` |  | bool |  | `true` for a balance-forward line created for the conversion. | `patient_transactions.pre_conversion` |

## `data/tooth_conditions.csv` (optional file)

Odontogram: existing restorations, missing teeth, watches, etc. (separate from procedures).

Lands in: `tooth_conditions`

Primary key: `source_id`

| Column | Key | Type | Req | Notes | iCoreOS column |
|---|---|---|---|---|---|
| `source_id` | PK | id | ✔ |  | `tooth_conditions.source_id` |
| `patient_source_id` | FK → `patients.csv` | ref → `patients.csv` | ✔ |  | `tooth_conditions.patient_id` |
| `tooth` |  | tooth | ✔ |  | `tooth_conditions.tooth_number` |
| `condition` |  | enum: `healthy`, `caries`, `restored`, `veneer`, `crown`, `buildup`, `bridge`, `implant`, `missing`, `extracted`, `root_canal`, `sealant`, `watch`, `impacted`, `unerupted`, `space_maintainer`, `fractured`, `fused`, `pontic`, `abfraction`, `referred`, `peg_lateral`, `custom` | ✔ |  | `tooth_conditions.condition` |
| `custom_label` |  | string (≤64) |  | Required when `condition` = `custom`. | `tooth_conditions.custom_label` |
| `surfaces` |  | enum_list: `whole`, `mesial`, `occlusal`, `distal`, `buccal`, `facial`, `lingual`, `incisal` |  | Default `whole`. | `tooth_conditions.surfaces` |
| `material` |  | enum: `gold`, `silver`, `white` |  |  | `tooth_conditions.material` |
| `provenance` |  | enum: `existing`, `completed`, `planned` |  | Default `existing`. | `tooth_conditions.provenance` |
| `charted_date` |  | date |  |  | `tooth_conditions.charted_at` |
| `provider_source_id` | FK → `providers.csv` | ref → `providers.csv` |  |  | `tooth_conditions.updated_by_provider_id` |
| `note` |  | string (≤65535) |  |  | `tooth_conditions.note` |

## `data/perio_measurements.csv` (optional file)

Perio charting: one row per exam × tooth × site (6 sites per tooth).

Lands in: `perio_measurements`

Primary key: `exam_source_id`, `tooth`, `site`

| Column | Key | Type | Req | Notes | iCoreOS column |
|---|---|---|---|---|---|
| `exam_source_id` | PK | string (≤255) | ✔ | Groups all rows of one perio exam. | `perio_measurements.batch_id` |
| `patient_source_id` | FK → `patients.csv` | ref → `patients.csv` | ✔ |  | `perio_measurements.patient_id` |
| `exam_date` |  | date | ✔ |  | `perio_measurements.exam_at` |
| `provider_source_id` | FK → `providers.csv` | ref → `providers.csv` |  |  | `perio_measurements.provider_id` |
| `tooth` | PK | tooth | ✔ |  | `perio_measurements.tooth_number` |
| `site` | PK | enum: `mesial_buccal`, `buccal`, `distal_buccal`, `mesial_lingual`, `lingual`, `distal_lingual` | ✔ |  | `perio_measurements.site` |
| `pocket_depth` |  | int |  | mm. | `perio_measurements.pocket_depth` |
| `recession` |  | int |  | mm (gingival margin; negative = hyperplasia). | `perio_measurements.recession` |
| `bleeding` |  | bool |  |  | `perio_measurements.bleeding` |
| `suppuration` |  | bool |  |  | `perio_measurements.suppuration` |
| `plaque` |  | bool |  |  | `perio_measurements.plaque` |
| `calculus` |  | bool |  |  | `perio_measurements.calculus` |
| `mgj` |  | int |  | Mucogingival junction, mm. | `perio_measurements.mgj` |

## `data/perio_tooth_findings.csv` (optional file)

Per-tooth perio findings for an exam (mobility, furcation).

Lands in: `perio_tooth_findings`

Primary key: `exam_source_id`, `tooth`

| Column | Key | Type | Req | Notes | iCoreOS column |
|---|---|---|---|---|---|
| `exam_source_id` | PK | string (≤255) | ✔ | Same value as in perio_measurements.csv. | `perio_tooth_findings.batch_id` |
| `patient_source_id` | FK → `patients.csv` | ref → `patients.csv` | ✔ |  | `perio_tooth_findings.patient_id` |
| `exam_date` |  | date | ✔ |  | `perio_tooth_findings.exam_at` |
| `tooth` | PK | tooth | ✔ |  | `perio_tooth_findings.tooth_number` |
| `mobility` |  | int |  | 0–3. | `perio_tooth_findings.mobility` |
| `furcation_buccal` |  | int |  | 0–3. | `perio_tooth_findings.furcation_buccal` |
| `furcation_lingual` |  | int |  | 0–3. | `perio_tooth_findings.furcation_lingual` |
| `furcation_mesial` |  | int |  | 0–3. | `perio_tooth_findings.furcation_mesial` |
| `furcation_distal` |  | int |  | 0–3. | `perio_tooth_findings.furcation_distal` |

## `data/clinical_notes.csv` (optional file)

Clinical / progress notes written by a provider.

Lands in: `chart_notes`

Primary key: `source_id`

| Column | Key | Type | Req | Notes | iCoreOS column |
|---|---|---|---|---|---|
| `source_id` | PK | id | ✔ |  | `chart_notes.source_id` |
| `patient_source_id` | FK → `patients.csv` | ref → `patients.csv` | ✔ |  | `chart_notes.patient_id` |
| `provider_source_id` | FK → `providers.csv` | ref → `providers.csv` | ✔ | Author. | `chart_notes.provider_id` |
| `note_date` |  | datetime | ✔ | When written. | `chart_notes.created_at` |
| `service_date` |  | date |  | Visit date the note is about. | `chart_notes.service_date` |
| `note_type` |  | enum: `soap`, `progress`, `treatment_plan`, `clinical` |  | Default `progress`. | `chart_notes.note_type` |
| `status` |  | enum: `draft`, `pending_review`, `signed`, `amended`, `locked` |  | Imported notes are normally `locked`. | `chart_notes.status` |
| `appointment_source_id` | FK → `appointments.csv` | ref → `appointments.csv` |  |  | `chart_notes.appointment_id` |
| `procedure_source_ids` | FK (list) → `procedures.csv` | string |  | `\|`-separated procedures.csv `source_id`s the note documents. | `chart_notes.treatment_plan_item_ids` |
| `tooth` |  | tooth |  |  | `chart_notes.tooth_number` |
| `code` |  | code |  |  | `chart_notes.cdt_code` |
| `content` |  | string (≤65535) | ✔ | Full note text. | `chart_notes.content` |
| `signed_at` |  | datetime |  |  | `chart_notes.signed_at` |

## `data/patient_notes.csv` (optional file)

Non-clinical account notes (billing, family, pop-ups, communication log).

Lands in: `patient_notes`

Primary key: `source_id`

| Column | Key | Type | Req | Notes | iCoreOS column |
|---|---|---|---|---|---|
| `source_id` | PK | id | ✔ |  | `patient_notes.source_id` |
| `patient_source_id` | FK → `patients.csv` | ref → `patients.csv` | ✔ |  | `patient_notes.patient_id` |
| `category` |  | enum: `general`, `administrative`, `billing`, `clinical_flag`, `family`, `legal`, `popup`, `hyg_recall`, `pending_treatment_followup`, `communication`, `personal` |  | Default `general`. `popup` shows when the chart opens. | `patient_notes.category` |
| `content` |  | string (≤65535) | ✔ |  | `patient_notes.content` |
| `created_at` |  | datetime |  |  | `patient_notes.created_at` |
| `author_name` |  | string (≤255) |  | Name of the staff member who wrote it. | `patient_notes.source_author_name_snapshot` |
| `claim_source_id` | FK → `claims.csv` | ref → `claims.csv` |  |  | `patient_notes.claim_id` |
| `appointment_source_id` | FK → `appointments.csv` | ref → `appointments.csv` |  |  | `patient_notes.appointment_id` |
| `pinned` |  | bool |  |  | `patient_notes.pinned` |

## `data/medical_alerts.csv` (optional file)

Allergies, medications, medical conditions, premedication flags.

Lands in: `patient_medical_alerts`

Primary key: `source_id`

| Column | Key | Type | Req | Notes | iCoreOS column |
|---|---|---|---|---|---|
| `source_id` | PK | id | ✔ |  | `patient_medical_alerts.source_id` |
| `patient_source_id` | FK → `patients.csv` | ref → `patients.csv` | ✔ |  | `patient_medical_alerts.patient_id` |
| `kind` |  | enum: `allergy`, `medication`, `condition`, `precaution`, `premedication` | ✔ |  | `patient_medical_alerts.kind` |
| `value` |  | string (≤255) | ✔ | e.g. `Penicillin`, `Lisinopril 10mg`, `Hypertension`. | `patient_medical_alerts.value` |
| `severity` |  | enum: `low`, `moderate`, `high`, `severe` |  |  | `patient_medical_alerts.severity` |
| `recorded_date` |  | date |  | Blank = unknown. | `patient_medical_alerts.recorded_at` |
| `active` |  | bool |  | Default `true`. `false` = resolved / no longer taking. | `patient_medical_alerts.cleared_at` |
| `note` |  | string (≤65535) |  |  | `patient_medical_alerts.note` |

## `data/recalls.csv` (optional file)

Recall / continuing-care schedule per patient.

Lands in: `patient_recalls`

Primary key: `source_id`

| Column | Key | Type | Req | Notes | iCoreOS column |
|---|---|---|---|---|---|
| `source_id` | PK | id | ✔ |  | `patient_recalls.id` |
| `patient_source_id` | FK → `patients.csv` | ref → `patients.csv` | ✔ |  | `patient_recalls.patient_id` |
| `type` |  | enum: `prophy`, `perio_maint`, `exam`, `pano`, `fmx`, `bitewings` | ✔ |  | `patient_recalls.type` |
| `interval_months` |  | int |  | Give months or days. | `patient_recalls.interval_months` |
| `interval_days` |  | int |  |  | `patient_recalls.interval_days` |
| `due_date` |  | date |  | Next due date in the source. | `patient_recalls.source_due_date` |
| `disabled` |  | bool |  |  | `patient_recalls.disabled` |

## `data/documents.csv` (optional file)

Scanned and attached files (forms, consents, insurance cards, EOBs, referral letters). Image studies go in imaging_*.csv instead.

Lands in: `documents`

Primary key: `source_id`

| Column | Key | Type | Req | Notes | iCoreOS column |
|---|---|---|---|---|---|
| `source_id` | PK | id | ✔ |  | `documents.source_id` |
| `patient_source_id` | FK → `patients.csv` | ref → `patients.csv` |  | Blank only for practice-level documents. | `documents.patient_id` |
| `file_path` |  | path | ✔ | e.g. `files/documents/P1001/consent-2024-03-01.pdf`. | `documents.storage_key` |
| `filename` |  | string (≤512) | ✔ | Name shown to staff. | `documents.filename` |
| `kind` |  | enum: `xray`, `photo`, `patient_photo`, `intraoral`, `pano`, `ceph`, `video`, `intake_form`, `patient_record`, `consent`, `treatment_plan`, `insurance_card`, `id_card`, `referral`, `statement`, `eob`, `prescription`, `lab_slip`, `perio_chart`, `other` | ✔ |  | `documents.kind` |
| `document_date` |  | datetime |  | When the document was created/scanned. | `documents.created_at` |
| `mime_type` |  | string (≤128) |  | e.g. `application/pdf`. | `documents.mime` |
| `sha256` |  | sha256 |  | Of the file bytes. | `documents.content_sha256` |
| `location_source_id` | FK → `locations.csv` | ref → `locations.csv` |  |  | `documents.location_id` |
| `claim_source_id` | FK → `claims.csv` | ref → `claims.csv` |  |  | `documents.claim_id` |
| `appointment_source_id` | FK → `appointments.csv` | ref → `appointments.csv` |  |  | `documents.appointment_id` |
| `note` |  | string (≤65535) |  |  | `documents.note` |

## `data/imaging_exams.csv` (optional file)

X-ray / photo studies (one row per exam: an FMX, a pano, a set of BWs).

Lands in: `imaging_exams`

Primary key: `source_id`

| Column | Key | Type | Req | Notes | iCoreOS column |
|---|---|---|---|---|---|
| `source_id` | PK | id | ✔ | Exam ID in the imaging system. | `imaging_exams.vendor_exam_id` |
| `patient_source_id` | FK → `patients.csv` | ref → `patients.csv` | ✔ |  | `imaging_exams.patient_id` |
| `location_source_id` | FK → `locations.csv` | ref → `locations.csv` | ✔ |  | `imaging_exams.location_id` |
| `exam_date` |  | datetime | ✔ |  | `imaging_exams.exam_date` |
| `imaging_system` |  | string (≤100) | ✔ | Source software, e.g. `dexis`, `sidexis`, `romexis`, `eaglesoft`. | `imaging_exams.provider` |
| `template` |  | string (≤128) |  | Mount/template name, e.g. `FMX 18`. | `imaging_exams.template` |
| `description` |  | string (≤65535) |  |  | `imaging_exams.description` |

## `data/imaging_images.csv` (optional file)

Each image file in an exam.

Lands in: `documents + imaging_document_references`

Primary key: `source_id`

| Column | Key | Type | Req | Notes | iCoreOS column |
|---|---|---|---|---|---|
| `source_id` | PK | id | ✔ | Image ID in the imaging system. | `documents.source_id` |
| `exam_source_id` | FK → `imaging_exams.csv` | ref → `imaging_exams.csv` | ✔ |  | `imaging_document_references.exam_id` |
| `patient_source_id` | FK → `patients.csv` | ref → `patients.csv` | ✔ | Must match the exam's patient. | `documents.patient_id` |
| `file_path` |  | path | ✔ | e.g. `files/imaging/P1001/EX-1/BW-R.dcm`. | `documents.storage_key` |
| `modality` |  | enum: `intraoral_xray`, `bitewing`, `periapical`, `pano`, `ceph`, `cbct`, `intraoral_photo`, `extraoral_photo`, `other` | ✔ |  | `documents.kind / imaging_exams.modalities` |
| `teeth` |  | tooth_list |  | Teeth visible in the image. | `imaging_exams.tooth_numbers` |
| `mount_position` |  | int |  | Slot in the mount template. | `documents.metadata` |
| `acquired_at` |  | datetime |  | Defaults to the exam date. | `documents.created_at` |
| `mime_type` |  | string (≤128) |  | e.g. `application/dicom`, `image/jpeg`. | `documents.mime` |
| `sha256` |  | sha256 |  |  | `documents.content_sha256` |

## Value types

| Type | How to write it |
|---|---|
| `string` | Free text. UTF-8. `max` gives the longest allowed length. |
| `id` | The source system's own stable identifier for the row (text, max 200). Must be unique within the file and never reused. |
| `ref` | A `source_id` from another file in the same package (named in the column description). |
| `date` | Calendar day, `YYYY-MM-DD`. |
| `datetime` | `YYYY-MM-DDTHH:MM:SS` on the practice's wall clock (the location's timezone), or with an explicit offset / `Z`. |
| `money` | Dollars with at most 2 decimals, `.` as decimal point, no `$` or thousands separator. May be negative only where stated. |
| `int` | Whole number. |
| `percent` | Whole number 0–100. |
| `bool` | `true` or `false`. |
| `enum` | Exactly one of the listed values (lower case). |
| `enum_list` | One or more listed values separated by `|`. |
| `phone` | 10 US digits, no punctuation (e.g. `5125550101`). |
| `email` | An email address. |
| `state` | Two-letter US state code, upper case. |
| `zip` | `12345` or `12345-6789`. |
| `tooth` | Universal numbering: permanent `1`–`32`, primary `A`–`T`. |
| `tooth_list` | One or more `tooth` values separated by `|`. |
| `code` | Procedure code as billed: CDT `D0000`–`D9999`, or the practice's own code. |
| `timezone` | IANA timezone name, e.g. `America/Chicago`. |
| `path` | Path of a file under `files/`, relative to the package root, using `/`. |
| `sha256` | 64 lower-case hex characters. |
