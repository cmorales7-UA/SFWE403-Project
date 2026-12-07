# Graduate application reporting stories

## SRS 9.6.1 — Review current applications for one degree program

As an authorized admissions user, I want to see the applications submitted to a degree program so I can review each applicant’s file alongside its current status.

**Acceptance criteria**

- Choose a degree program. Retrieve its current submitted applications from the back end and show each application’s status.
- Include applicant details, program and application information, education history, materials, recommendation information, and supplemental responses.
- Display the results on screen and download the same rows and columns as CSV.

## SRS 9.6.2 — Build a report with selected fields and filters

As an authorized admissions user, I want to choose the columns and filter conditions for a report so I can answer a specific question about applicants.

**Acceptance criteria**

- Select the fields to display. Apply multiple filters together to current back-end records.
- Combine filters for name, citizenship, program, campus, term, ethnicity, supplemental responses, application status, and decision.
- Show only matching rows and the selected columns. Download those results in the same column order as the on-screen report.

## SRS 9.6.3 — Find recommended and matriculating applicants

As a Graduate College administrator or program advisor, I want to find applicants recommended for admission or intending to matriculate so I can follow up with the right group.

**Acceptance criteria**

- Choose an authorized program and select Recommend or Intent to Matriculate.
- Use saved recommendations and recorded matriculation status. An acceptance by itself does not establish an intent to matriculate.
- Show matching applicants’ personal information, application details, and education history on screen and in CSV.

## SRS 9.6.4 — Review denied and deferred applications

As a Graduate College administrator or program advisor, I want to see denied and deferred applications for my selected program so I can distinguish denials from decisions the program has postponed.

**Acceptance criteria**

- Read the selected program’s current records from the back end and include denied or deferred cases.
- Identify the outcome for each case and show the applicant’s personal information, application details, and education history.
- The on-screen report and CSV contain the same cases and outcomes.

## SRS 9.6.5 — Review applications still under evaluation

As a Graduate College administrator or program advisor, I want to see which applications in a program are still in review so I can follow up on outstanding reviews.

**Acceptance criteria**

- Include only records whose current application status is In Review for the selected program.
- Show applicant personal information, application details, and education history.
- Include the application materials, recommendation contacts, supplemental answers, and current status in both the on-screen table and the CSV.

## SRS 9.6.6 — Compare application counts across programs and applicant groups

As a Graduate College administrator or program advisor, I want to chart application counts so I can compare programs and see how a program’s applicant pool varies by term and applicant characteristics.

**Acceptance criteria**

- Generate charts from current back-end records within the user’s authorized programs.
- Compare degree programs or select a program and group its applications by ethnicity, legal residence country, recorded gender, campus (Main, Online, Distance), prior degree type, or previous degree from the University of Arizona.
- Support comparisons by term, application status, and saved decision, including Recommend, Deny, and Defer. Label each group and show its count.
