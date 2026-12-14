# YouTube Channel Report (n8n)

Enter a channel handle and get subscribers, total views and stats for the latest 25 videos, sorted by views, with engagement rate. Uses public data only, so no Google sign-in is needed.

## Setup
1. **Get a free API key:** in [Google Cloud Console](https://console.cloud.google.com), create a project, enable **YouTube Data API v3**, then go to Credentials → Create credentials → API key.
2. **Import:** in n8n, create a workflow, open the ⋯ menu, choose **Import from File** and pick `workflow.json`.
3. **Add the key:** open **Get channel**, create a **Query Auth** credential with Name `key` and Value set to your API key. Select it in **Get uploads** and **Get video stats** too.
4. **Set the channel:** in **Your channel**, replace `@YouTube` with any handle.
5. Click **Execute workflow**. Results appear in **Build report**.

Never commit your API key to GitHub.

## Ideas
Swap the manual trigger for a Schedule Trigger, or add a Google Sheets or email node after **Build report**.
