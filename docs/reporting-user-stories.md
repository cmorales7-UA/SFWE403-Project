# Graduate application reporting user stories

## SRS 9.6.1: Current graduate application report

As an authorized admissions user, I want to generate a report of current submitted applications for a degree program so I can review the applicants and their application files.

### Acceptance criteria

- Select a degree program that the user is authorized to access.
- Retrieve current submitted applications from the back end. Exclude drafts and finalized applications from this report; retain them in the application status history.
- Include personal information, citizenship and residency, ethnicity, program, campus, term, payment and submission date.
- Include education history, degree information, credits, dates, GPA and transcript information.
- Include CV or resume, personal statement, the name, title, affiliation and contact information for at least three reference slots, and recommendation receipt information when recorded.
- Include sponsor, TA/RA, funding, English proficiency (when applicable) and program-specific supplemental answers.
- Show the current application status. Display the report in the GUI and export the same records and fields as CSV.

## SRS 9.6.2: Tailored graduate application report

As an authorized admissions user, I want to choose report fields and filters so I can review the applicant information relevant to my work.

### Acceptance criteria

- Select an authorized degree program and one or more output columns.
- Retrieve current back-end records and apply selected filters together.
- Support filtering by full name, citizenship, visa, military affiliation, previous UA affiliation and resident tuition eligibility.
- Support filtering by program, campus, term and ethnicity.
- Support filtering by sponsor, TA/RA, funding, English proficiency and program-specific supplemental responses.
- Support application status and decision filters, including Recommend, Defer, Deny and Intent to Matriculate.
- Show matching records and selected columns in the GUI and export the same projection and order as CSV.

## SRS 9.6.3: Accepted / approved application report

As a Graduate College administrator or graduate program advisor, I want to report on recommended or matriculating applicants so I can follow up on applicants who have progressed toward admission.

### Acceptance criteria

- Both authorized roles can choose a degree program they can access and generate the report from saved back-end records.
- Filter by Recommend or Intent to Matriculate. Acceptance alone is not evidence of intent to matriculate.
- Include personal information, ethnicity, application and program information, payment, submission date, education history and transcript information.
- Display the results in the GUI and export the same records and fields as CSV.

## SRS 9.6.4: Denied or deferred application report

As a Graduate College administrator or graduate program advisor, I want to report on denied or deferred applications so I can review cases that did not progress toward immediate admission.

### Acceptance criteria

- Both authorized roles can select a degree program they can access and retrieve the current records from the back end.
- Include only denied or deferred applications and identify the recorded outcome.
- Include personal information, ethnicity, application and program information, payment, submission date, education history and transcript information.
- Display the results in the GUI and export the same records and fields as CSV.

## SRS 9.6.5: Pending / in-review application report

As a Graduate College administrator or graduate program advisor, I want to report on applications under review so I can follow up on outstanding evaluations.

### Acceptance criteria

- Both authorized roles can select a degree program they can access.
- Retrieve records from the back end and include only applications whose current status is In Review.
- Include personal information, ethnicity, program, campus, term, payment, submission date, education history, transcripts, materials, recommendation contacts and receipt information, supplemental answers and current status.
- Display the results in the GUI and export the same records and fields as CSV.

## SRS 9.6.6: Graphical analysis report

As a Graduate College administrator or graduate program advisor, I want to generate charts of application data so I can compare programs and applicant groups.

### Acceptance criteria

- Both authorized roles can generate charts from current back-end data within their application access scope.
- Compare application counts by degree program or program type.
- For a selected program, compare counts by ethnicity, country of legal residence, recorded gender, campus (Main, Online, Distance), prior degree type and whether the applicant previously earned a UA degree.
- Compare counts by term, application status (In Process, Submitted, In Review) and decision (Recommend, Deny, Defer).
- Display labeled categories and accurate counts; identify missing data without inventing values.

## Shared verification

- Enforce role and program access on the server for both GUI and CSV, including direct requests.
- Use real saved data; missing fields remain blank or are labeled Not recorded.
- Protect confidential letters and credentials; reports include reference/receipt metadata, not authorization codes or letter contents.
- Escape spreadsheet formulas in exported applicant-supplied text.
- Verify all six report types, combined filters, CSV parity, permission failures, empty results and regression tests before merging.
