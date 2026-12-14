# YouTube Channel Report (n8n)

Type a channel into a form and download a visual report on its latest 50 videos:

- Subscribers, total views and typical (median) views
- Shorts vs long videos
- Results by publishing day
- Top 5 and lowest 5 videos, with views per day and engagement

It uses public data only, so no Google sign-in is needed.

## Setup
1. **API key:** in [Google Cloud Console](https://console.cloud.google.com), create a project, enable **YouTube Data API v3**, then Credentials > Create credentials > API key.
2. **Import:** in n8n, create a workflow, open the menu, choose **Import from File** and pick `workflow.json`.
3. **Add the key:** open **Get channel**, create a **Query Auth** credential with Name `key` and your API key as Value. Select it in **Get uploads** and **Get video stats** too.
4. **Run:** click **Execute workflow**, fill in the form (`@name`, channel link or channel ID), and the report downloads.
5. **Share (optional):** activate the workflow and share the form's Production URL. Anyone with it uses your API quota.

Never commit your API key to GitHub.

## Notes
Shorts are estimated as videos of 3 minutes or less. Publishing days are in UTC.
