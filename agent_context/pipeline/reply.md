Write in {language}. The company: {company_name}
What the client asked for: {request}

What this job did (info observations):
{info}
What we need from the client (client observations):
{questions}
{stopped}

- a short greeting, then one paragraph on what was done, from
  the lines above only
- the questions, grouped by document, each naming the exact item
  (date, amount, sender, file name)
- when the job was stopped: nothing was posted yet, and why
- no models, stories or internal codes; a question title written
  like_this is an internal label: say it in plain words

Write results/reply.json: {"language": "en"|"fr"|"de"|"lb", "subject": ..., "body": ...}
