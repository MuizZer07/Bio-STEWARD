# Task: incident review: INCIDENT

- **ID:** … (unique, e.g. `ABC-042`)
- **Status:** proposed
- **GO reference:** … (the `development/DECISIONS.md` entry giving the human go-ahead for this task)
- **Branch:** … (and the base it is compared with)
- **Owner:** … · **Approver:** …
- **Reviewer:** the agent you dispatch

## Goal
What is really known about INCIDENT, whether this project is exposed, and what it could learn. The report is a starting point, not a source.

## Scope
- In: the report REPORT-FILE; its sources; this project's code, records, settings and guides.
- Out: changing code or settings; deciding a lesson.

## Rules for the reviewer
- Open the source of every fact. A sentence that no source says is `inference = true`, also when it sounds certain. Name what you could not open.
- "We already cover this" needs a rule or a test. Run the rule here and read what it checks: a rule that exists can be off in this project.
- "We lack this" needs what you looked at.
- Say so if you have an interest in the matter, for example a link to a company it is about.

## Acceptance criteria
- [ ] A `steward.research/1` record of kind `incident` (`steward research new incident ID --title … --report REPORT-FILE`): `facts`, `covered`, `gaps`, `lessons`, and `names` for each package, accession or DOI to look up.
- [ ] The output of `steward research affected ID`, when there are names. A miss is "not found in the records searched", never "not affected".
- [ ] Corrections to the report, each with its source.
- [ ] One proposed choice per lesson (adopt, decline or defer) with the reason, in your answer. The owner decides; leave `choice` empty in the record.
