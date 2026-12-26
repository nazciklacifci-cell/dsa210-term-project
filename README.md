# What Gets a Reply? Analyzing Our Sponsorship Outreach Emails

## Motivation
As VP of Organization at Sabancı University's Economics and Business Club (EIK),
I manage our sponsorship outreach to companies. Many emails never get a reply.
In this project I analyze our outreach emails to understand what affects
whether a company replies, and how fast.

## Data
- Source: my personal Gmail (I am included on all sponsorship emails), exported with Google Takeout
- Size: 219 outreach conversations with 207 companies
- Period: July 2026 – December 2026 (exported on 16 December 2026)
- I managed the sponsorship team as VP of Organization and drafted the outreach
  emails; some were sent from the club's shared sponsorship account (which I use),
  and some from team members' university accounts. Team members are not identified.
- Privacy: raw emails are NOT shared in this repo. Company names and email
  addresses are replaced with anonymous IDs (Company_001, Company_002, ...).
  Only the anonymized table `emails_dataset.csv` is shared.

### Columns of `emails_dataset.csv`
| column | meaning |
|---|---|
| company_id | anonymous company ID |
| sent_by | who sent the first email: `naz`, `shared_account` or `teammate` |
| first_sent | date and time of the first email (Istanbul time) |
| weekday, hour, month | when the first email was sent |
| subject_length | number of characters in the subject line |
| has_attachment | 1 if the first email had an attachment (e.g. sponsorship deck) |
| n_followups | number of follow-up emails sent before a reply (or in total if no reply) |
| replied | 1 if the company replied (automatic replies are not counted) |
| reply_after | which email the reply came after: `initial`, `followup_1`, `followup_2`, ... |
| days_to_reply_total | days from the first email to the reply |
| days_since_last_email | days from our last email to the reply |

## How the dataset is built
`parse_mbox.py` reads only the headers (date, sender, recipient, subject) of the
Takeout `.mbox` file, groups messages into conversations and computes the columns above:

```
python3 parse_mbox.py "path/to/file.mbox" output_folder
```

## Research Questions
1. Does the day of the week or the time of day of sending affect the reply rate?
2. Do follow-up emails increase the chance of a reply?
3. How long does it usually take to get a reply?

## Plan
- [x] Export emails with Google Takeout
- [x] Extract features into an anonymized CSV
- [x] Exploratory data analysis and visualizations (see [eda.ipynb](eda.ipynb))
- [ ] Hypothesis tests
- [ ] Results and conclusions
