// Cloudflare Worker: starts the publish workflow on time, because GitHub's own schedule skips runs.
// GH_TOKEN is a secret: fine-grained, this repo only, Actions read and write.
const URL = "https://api.github.com/repos/mattymnt/serie-a-predictor/actions/workflows/page.yml/dispatches";

export default {
  async scheduled(event, env) {
    const response = await fetch(URL, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${env.GH_TOKEN}`,
        Accept: "application/vnd.github+json",
        "User-Agent": "cron-worker",
      },
      body: JSON.stringify({ ref: "main" }),
    });
    // throwing marks the run as failed in Cloudflare's log
    if (!response.ok) throw new Error(`GitHub answered ${response.status}: ${await response.text()}`);
  },
};
