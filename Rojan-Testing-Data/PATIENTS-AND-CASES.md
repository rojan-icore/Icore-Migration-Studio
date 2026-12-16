# Rojan Testing Data: every patient and what it tests

100 patients (IDs 1001–1100) plus non-patient guarantors (IDs 2001+). Balance is the sum of the
patient's ledger lines (positive = owes the practice, negative = credit).

| Patient ID | Name | Born | Insurance | Appts | Balance | Test cases |
|---|---|---|---|---|---|---|
| 1001 | Marcus Whitfield | 1982-03-09 | primary: Acme Logistics (ppo), secondary: Riverbend Hospital (ppo) | 6 | 0.00 | Guarantor of a family of 4; Primary PPO + secondary through spouse (dual coverage); Secondary claims; Has an appointment today (2026-12-15); Has a scanned insurance card (document) |
| 1002 | Elena Whitfield | 1984-07-21 | primary: Riverbend Hospital (ppo), secondary: Acme Logistics (ppo) | 4 | 0.00 | Own PPO primary + spouse's PPO secondary; Penicillin allergy; Has unscheduled planned treatment; Has a scanned insurance card (document) |
| 1003 | Noah Whitfield | 2014-05-02 | primary: Acme Logistics (ppo), secondary: Riverbend Hospital (ppo) | 6 | 0.00 | Child on both parents' plans; No own email/phone (contact via guarantor); Sealants |
| 1004 | Lily Whitfield | 2020-11-14 | primary: Acme Logistics (ppo), secondary: Riverbend Hospital (ppo) | 4 | 0.00 | Young child: primary teeth (letters A–T); Fluoride varnish; Guardian links to both parents |
| 1005 | Grace Okafor | 1988-06-03 | none (self-pay) | 6 | 0.00 | Self-pay (no insurance); Pays with CareCredit; Divorced single parent guarantor |
| 1006 | Isaac Okafor | 2011-07-16 | none (self-pay) | 6 | 0.00 | Self-pay child; guarantor is parent |
| 1007 | Hannah Lindgren | 1997-05-03 | none (self-pay) | 5 | -160.00 | Credit balance (overpaid, money on account); Has unscheduled planned treatment |
| 1008 | Owen Delgado | 1975-11-17 | primary: Hill Country Schools (ppo) | 6 | 0.00 | Overpayment refunded by check (refund ledger line) |
| 1009 | Wyatt Coleman | 1993-08-02 | primary: Self-employed (individual) (indemnity) | 4 | 0.00 | Unpaid balance over 120 days; Indemnity plan, out of network (no write-off) |
| 2001 | Rosa Morales | 1995-03-13 | none (self-pay) | 0 | 0.00 | NON-PATIENT guarantor / guardian (patient_status non_patient); Spanish speaker, prefers phone |
| 1010 | Mateo Morales | 2018-02-17 | primary: Texas Kids Medicaid (medicaid) | 5 | 0.00 | Medicaid child; Guarantor and subscriber is a non-patient; Medicaid write-offs |
| 1011 | Harold Fischer | 1935-01-30 | primary: Riverbend Hospital (ppo) TERMINATED | 3 | 0.00 | DECEASED patient (no future appointments); Widowed, age 90+; Terminated insurance; Blood thinner + high BP alerts |
| 1012 | Chloe Brooks | 1999-10-13 | none (self-pay) | 0 | 185.00 | INACTIVE patient (no visits since 2019); Opening balance carried from old system |
| 1013 | Daniel Hayes | 1979-04-12 | primary: Riverbend Hospital (ppo) TERMINATED, primary: Hill Country Schools (ppo) | 5 | 0.00 | Changed insurance: old plan terminated 2025-12-31, new plan from 2026-01-01; Claims on both plans |
| 1014 | Zoe Nakamura | — | none (self-pay) | 6 | 0.00 | MISSING date of birth (warning case) |
| 1015 | Seán O'Brien | 1990-06-16 | none (self-pay) | 5 | 260.00 | Apostrophe in last name + accented first name; Middle initial |
| 1016 | María José García-López | 1985-10-21 | none (self-pay) | 6 | 0.00 | Accents + hyphenated surname; Preferred name 'Majo'; Spanish speaker |
| 1017 | Thảo Nguyễn | 2000-07-10 | none (self-pay) | 6 | 0.00 | Vietnamese diacritics (UTF-8); Vietnamese speaker |
| 1018 | Alexandria Penelope Vanderbilt-Montgomery-Ashworth | 1968-04-02 | none (self-pay) | 5 | 185.00 | Very long first and last name |
| 1019 | Robert Kim | 1963-03-03 | none (self-pay) | 5 | -25.00 | Preferred name differs from legal name (Robert → Bob) |
| 1020 | Ella Sullivan | 1981-11-24 | none (self-pay) | 6 | 0.00 | Do-not-text; prefers email |
| 1021 | Samuel Tran | 1974-11-08 | none (self-pay) | 6 | 260.00 | No contact info at all (no phone, email or address); Do-not-call |
| 1022 | Michael Johnson | 1980-04-12 | none (self-pay) | 7 | 260.00 | Same name as another patient (Michael Johnson, born 1980); Has a cancelled or no-show appointment |
| 1023 | Michael Johnson | 1992-09-03 | none (self-pay) | 4 | 0.00 | Same name as another patient (Michael Johnson, born 1992) |
| 1024 | Dorothy Hughes | 1930-02-14 | none (self-pay) | 6 | 0.00 | Age 96 (born 1930); Premedication required (heart valve); Diabetes |
| 1025 | Aria Patel | 2024-08-08 | none (self-pay) | 6 | 0.00 | Toddler, age 2: first visit, primary teeth |
| 1026 | Nina Patel | 1992-07-05 | none (self-pay) | 5 | 0.00 | Parent/guarantor of toddler |
| 1027 | Victor Shah | 1969-12-28 | primary: Hill Country Schools (ppo) | 11 | 189.12 | Periodontal patient: SRP 4 quadrants, then perio maintenance; 3-month perio recall; Perio charting; Diabetic; Has a scanned insurance card (document); Has X-ray images (imaging exam) |
| 1028 | Linda Carter | 1962-02-25 | primary: Acme Logistics (ppo) | 11 | 0.00 | Periodontal patient on perio maintenance; Perio charting |
| 1029 | Ethan Foster | 1977-09-22 | primary: Acme Logistics (ppo) | 7 | 0.00 | Root canal + build-up + crown on tooth 19 (major, 50%); Planned 3-unit bridge 3–5 (teeth 3|4|5); Has a scanned insurance card (document); Has X-ray images (imaging exam) |
| 1030 | Ruby Ramirez | 1965-11-27 | primary: Riverbend Hospital (ppo) | 8 | 1100.00 | Implant case: tooth 30 extracted, implant + implant crown; Out-of-network PPO; Has a scanned insurance card (document); Has X-ray images (imaging exam) |
| 1031 | Leo Bennett | 1987-08-27 | primary: Acme Logistics (ppo) | 6 | 0.00 | DENIED claim (frequency limit); patient billed in full |
| 1032 | Nora Whitaker | 1982-10-12 | primary: Hill Country Schools (ppo) | 6 | 0.00 | PARTIALLY paid claim (payer paid less than estimate) |
| 1033 | Henry Sullivan | 1991-06-02 | primary: Acme Logistics (ppo) | 6 | 599.08 | Claims still pending (sent, no payment yet); Has unscheduled planned treatment |
| 1034 | Sophia Kim | 1998-05-27 | primary: Acme Logistics (ppo) | 6 | 450.00 | Practice code WHITEN (not insurance-billable, not CDT) |
| 1035 | Caleb Hayes | 2002-06-08 | none (self-pay) | 9 | 1245.00 | NO-SHOW appointments + practice code NOSHOW fee; Cancelled appointment with reason |
| 1036 | Mia Foster | 1995-05-08 | primary: Hill Country Schools (ppo) | 5 | 0.00 | Latex + codeine allergies |
| 1037 | Liam Bennett | 1986-08-10 | primary: Hill Country Schools (ppo) | 5 | 0.00 | Patient memo with line breaks, commas and double quotes (CSV quoting); Has unscheduled planned treatment |
| 1038 | Aria Coleman | 2004-05-12 | none (self-pay) | 4 | 0.00 | BLANK chart number (iCoreOS assigns the next one) |
| 1039 | Isabella Reyes | 1996-08-09 | none (self-pay) | 1 | 0.00 | NEW patient: future first visit only, no history |
| 1040 | Owen Tran | 1980-12-05 | primary: Acme Logistics (ppo) | 9 | 0.00 | Treatment plan with proposed, accepted and declined items; Has a cancelled or no-show appointment |
| 1041 | Harper Delgado | 1989-01-23 | none (self-pay) | 5 | 0.00 | Referral source + emergency contact |
| 1042 | David Okafor | 1984-01-03 | none (self-pay) | 7 | 0.00 | Emergency visit: limited exam, PA x-ray, palliative; Paid by card 45 days later |
| 1043 | Michael Delgado | 1944-07-11 | none (self-pay) | 5 | 185.00 | Generic household head (self-pay) |
| 1044 | Ruby Delgado | 1946-12-14 | none (self-pay) | 6 | 0.00 | Generic spouse (self-pay); Has an appointment today (2026-12-15) |
| 1045 | James Tran | 1981-12-05 | primary: Hill Country Schools (ppo) | 6 | 0.00 | Generic household head on plan 2 |
| 1046 | Aria Tran | 1985-10-18 | primary: Hill Country Schools (ppo) | 6 | 0.00 | Generic spouse on household head's plan |
| 1047 | Henry Tran | 2018-03-23 | primary: Hill Country Schools (ppo) | 4 | 0.00 | Generic child of household |
| 1048 | David Tran | 2020-04-20 | primary: Hill Country Schools (ppo) | 5 | 0.00 | Generic child of household |
| 1049 | Sophia Tran | 2018-09-12 | primary: Hill Country Schools (ppo) | 4 | 0.00 | Generic child of household |
| 1050 | Liam Lindgren | 1959-06-11 | primary: Hill Country Schools (ppo) | 6 | 0.00 | Generic household head on plan 2 |
| 1051 | Layla Lindgren | 1962-06-05 | primary: Hill Country Schools (ppo) | 4 | 0.00 | Generic spouse on household head's plan |
| 1052 | Nora Coleman | 1992-04-15 | none (self-pay) | 6 | 0.00 | Generic single parent |
| 1053 | Sophia Coleman | 2018-12-24 | none (self-pay) | 5 | 0.00 | Generic child of single parent |
| 1054 | Ava Fischer | 1970-07-12 | primary: Acme Logistics (ppo) | 5 | 0.00 | Generic adult (insured); Has a cancelled or no-show appointment |
| 1055 | Isaac Shah | 1980-01-05 | primary: Hill Country Schools (ppo) | 5 | 0.00 | Generic adult (insured) |
| 1056 | Ethan Okafor | 1958-07-27 | none (self-pay) | 5 | 0.00 | Generic household head (self-pay); Has unscheduled planned treatment |
| 1057 | Harper Okafor | 1962-04-18 | none (self-pay) | 4 | 260.00 | Generic spouse (self-pay) |
| 1058 | David Okafor | 1957-09-03 | primary: Riverbend Hospital (ppo) | 5 | 0.00 | Generic household head on plan 3; Has unscheduled planned treatment |
| 1059 | Nora Okafor | 1959-03-09 | primary: Riverbend Hospital (ppo) | 5 | 0.00 | Generic spouse on household head's plan |
| 1060 | Daniel Patel | 1956-02-26 | primary: Self-employed (individual) (indemnity) | 5 | 0.00 | Generic household head on plan 4 |
| 1061 | Harper Patel | 1953-07-14 | primary: Self-employed (individual) (indemnity) | 6 | 0.00 | Generic spouse on household head's plan; Has an appointment today (2026-12-15); Has unscheduled planned treatment |
| 1062 | Ruby Delgado | 1998-07-04 | primary: Acme Logistics (ppo) | 6 | 0.00 | Generic single parent; Has unscheduled planned treatment |
| 1063 | Aria Delgado | 2021-05-19 | primary: Acme Logistics (ppo) | 5 | 0.00 | Generic child of single parent |
| 1064 | Elijah Lindgren | 1993-03-05 | primary: Acme Logistics (ppo) | 4 | 0.00 | Generic household head on plan 1 |
| 1065 | Chloe Lindgren | 1994-02-13 | primary: Acme Logistics (ppo) | 5 | 0.00 | Generic spouse on household head's plan |
| 1066 | Isaac Lindgren | 2014-07-01 | primary: Acme Logistics (ppo) | 5 | 0.00 | Generic child of household |
| 1067 | Mia Lindgren | 2011-09-15 | primary: Acme Logistics (ppo) | 4 | 0.00 | Generic child of household |
| 1068 | Harper Hayes | 1985-09-17 | primary: Hill Country Schools (ppo) | 6 | 0.00 | Generic single parent |
| 1069 | Mia Hayes | 2012-02-19 | primary: Hill Country Schools (ppo) | 6 | 25.92 | Generic child of single parent |
| 1070 | Daniel Hughes | 1972-07-19 | none (self-pay) | 5 | 0.00 | Generic household head (self-pay) |
| 1071 | Chloe Hughes | 1976-01-28 | none (self-pay) | 9 | 0.00 | Generic spouse (self-pay) |
| 1072 | Liam Hughes | 2021-10-05 | none (self-pay) | 5 | 0.00 | Generic child of household |
| 1073 | Ava Hughes | 2013-05-10 | none (self-pay) | 6 | 0.00 | Generic child of household |
| 1074 | Henry Hughes | 2018-06-19 | none (self-pay) | 5 | 0.00 | Generic child of household; Has a cancelled or no-show appointment |
| 1075 | David Tran | 1972-11-25 | none (self-pay) | 5 | 0.00 | Generic household head (self-pay) |
| 1076 | Olivia Tran | 1976-07-22 | none (self-pay) | 4 | 0.00 | Generic spouse (self-pay) |
| 1077 | Henry Tran | 2021-03-04 | none (self-pay) | 5 | 0.00 | Generic child of household |
| 1078 | James Tran | 2017-03-01 | none (self-pay) | 5 | 0.00 | Generic child of household |
| 1079 | Elijah Hayes | 1956-04-22 | none (self-pay) | 5 | 0.00 | Generic household head (self-pay); Has unscheduled planned treatment |
| 1080 | Chloe Hayes | 1960-12-28 | none (self-pay) | 6 | 260.00 | Generic spouse (self-pay) |
| 1081 | James Hughes | 1972-12-12 | primary: Acme Logistics (ppo) | 5 | 0.00 | Generic household head on plan 1 |
| 1082 | Layla Hughes | 1976-09-04 | primary: Acme Logistics (ppo) | 4 | 0.00 | Generic spouse on household head's plan |
| 1083 | Caleb Hughes | 2011-02-08 | primary: Acme Logistics (ppo) | 6 | 0.00 | Generic child of household; Has a cancelled or no-show appointment |
| 1084 | Ava Hughes | 2013-09-08 | primary: Acme Logistics (ppo) | 5 | 0.00 | Generic child of household |
| 1085 | Ethan Hughes | 2022-01-11 | primary: Acme Logistics (ppo) | 5 | 0.00 | Generic child of household |
| 1086 | Owen Sullivan | 1980-02-14 | primary: Riverbend Hospital (ppo) | 7 | 0.00 | Generic single parent; Has an appointment today (2026-12-15) |
| 1087 | Layla Sullivan | 2018-11-17 | primary: Riverbend Hospital (ppo) | 5 | 0.00 | Generic child of single parent |
| 1088 | Hannah Hayes | 2006-05-13 | primary: Riverbend Hospital (ppo) | 6 | 0.00 | Generic adult (insured) |
| 1089 | Lucas Tran | 1945-10-08 | primary: Acme Logistics (ppo) | 6 | 0.00 | Generic household head on plan 1 |
| 1090 | Lily Tran | 1946-04-01 | primary: Acme Logistics (ppo) | 5 | 0.00 | Generic spouse on household head's plan |
| 1091 | Elijah Patel | 1977-01-15 | primary: Hill Country Schools (ppo) | 6 | 0.00 | Generic single parent |
| 1092 | Ruby Patel | 2014-05-24 | primary: Hill Country Schools (ppo) | 6 | 0.00 | Generic child of single parent; Has a cancelled or no-show appointment |
| 1093 | Leo Hayes | 1989-03-10 | primary: Hill Country Schools (ppo) | 5 | 0.00 | Generic household head on plan 2 |
| 1094 | Grace Hayes | 1993-11-08 | primary: Hill Country Schools (ppo) | 4 | 0.00 | Generic spouse on household head's plan |
| 1095 | Lucas Hayes | 2011-06-23 | primary: Hill Country Schools (ppo) | 5 | 0.00 | Generic child of household |
| 1096 | Ethan Hayes | 2013-09-23 | primary: Hill Country Schools (ppo) | 5 | 0.00 | Generic child of household |
| 1097 | Layla Hayes | 2013-11-19 | primary: Hill Country Schools (ppo) | 6 | 0.00 | Generic child of household |
| 1098 | Mia Hayes | 1962-12-27 | primary: Hill Country Schools (ppo) | 5 | 0.00 | Generic adult (insured) |
| 1099 | Elijah Lindgren | 1997-12-05 | primary: Acme Logistics (ppo) | 6 | 0.00 | Generic adult (insured) |
| 1100 | Henry Coleman | 1995-01-20 | none (self-pay) | 4 | 185.00 | Generic adult (self-pay); Has unscheduled planned treatment |
