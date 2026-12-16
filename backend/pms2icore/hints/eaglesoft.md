# Eaglesoft (Patterson) PPM / SQL Anywhere

Each CSV is a source table. patient_id is char(5), provider_id char(3): trim padding. Datetimes are office local SQL Anywhere values, often `%Y-%m-%d %H:%M:%S.%f`.

- patient.sex M/F/U; marital_status M/S/D/W; status A/I; death_indicator Y means deceased; patient_status N means non-patient; responsible_party is guarantor patient_id.
- employer is the insurance plan; insurance_company is the payer. patient.prim_* and sec_* describe primary and secondary policies. Relationship S self, W spouse, C child, O other.
- appointment.classification 1 patient, 2 block. arrival_status 3/4 or walkout_time means completed; 5 means cancelled. confirmation_status 1 means confirmed. location_id is a chair. appointment_provider links providers.
- existing_services completed work; planned_services treatment plans: P proposed, A accepted, R declined, F/C completed, W voided.
- transactions_header.type S charge, P patient payment, I insurance payment, C credit/write-off, A adjustment, D refund or balance forward. amount is already signed. transactions_detail links patient and provider.
- insurance_claim prim_status/sec_status: P paid, O open, D denied. Secondary coverage is a separate claim. Claim lines come from transactions_header type S with that claim_id.
- alert + patient_alerts are medical alerts; recalls + patient_recalls are recalls. interval_type M/W/D/Y.
- operatory_notes.note_type C chart, P perio, A account.
- documents.csv, imaging_exams.csv and imaging_images.csv are built by the fixed Eaglesoft file stage (eaglesoft_files.py); do not map them.
- Most target files come from the checked Eaglesoft template; AI maps only the targets it cannot cover.
