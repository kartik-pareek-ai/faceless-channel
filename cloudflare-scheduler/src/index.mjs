const API_ROOT = "https://api.github.com";
const API_VERSION = "2026-03-10";
// Primary slot 17:00 IST = 11:30 UTC. Worker checks 11:35-14:00 UTC (17:05-19:30 IST).
const PRIMARY_HOUR_UTC = 11;
const PRIMARY_MINUTE_UTC = 30;
const FALLBACK_DELAY_MINUTES = 5;
const FALLBACK_END_HOUR_UTC = 14;
const MAX_RUNS_PER_DAY = 3;

function headers(token) {
  if (!token) {
    throw new Error("Missing Cloudflare secret: GITHUB_TOKEN");
  }

  return {
    Accept: "application/vnd.github+json",
    Authorization: `Bearer ${token}`,
    "Content-Type": "application/json",
    "User-Agent": "faceless-daily-dispatch",
    "X-GitHub-Api-Version": API_VERSION,
  };
}

async function githubRequest(url, token, init = {}) {
  const response = await fetch(url, {
    ...init,
    headers: { ...headers(token), ...init.headers },
  });

  if (!response.ok) {
    const body = (await response.text()).slice(0, 500);
    throw new Error(`GitHub API returned ${response.status}: ${body}`);
  }

  return response;
}

function utcMinute(day, hour, minute) {
  return Date.UTC(
    day.getUTCFullYear(),
    day.getUTCMonth(),
    day.getUTCDate(),
    hour,
    minute,
  );
}

export default {
  async scheduled(controller, env) {
    const scheduledAt = new Date(controller.scheduledTime);
    const dailyRunAt = utcMinute(scheduledAt, PRIMARY_HOUR_UTC, PRIMARY_MINUTE_UTC);
    const fallbackStartsAt = dailyRunAt + FALLBACK_DELAY_MINUTES * 60_000;
    const fallbackEndsAt = utcMinute(scheduledAt, FALLBACK_END_HOUR_UTC, 0);

    if (
      scheduledAt.getTime() < fallbackStartsAt ||
      scheduledAt.getTime() >= fallbackEndsAt
    ) {
      return;
    }

    const repo = `${env.GITHUB_OWNER}/${env.GITHUB_REPO}`;
    const workflow = encodeURIComponent(env.GITHUB_WORKFLOW);
    const branch = encodeURIComponent(env.GITHUB_REF);
    const runsUrl =
      `${API_ROOT}/repos/${repo}/actions/workflows/${workflow}/runs` +
      `?branch=${branch}&per_page=100`;
    const tokenHeaders = headers(env.GITHUB_TOKEN);
    const runsResponse = await githubRequest(
      runsUrl,
      env.GITHUB_TOKEN,
      { headers: tokenHeaders },
    );
    const { workflow_runs: runs = [] } = await runsResponse.json();
    const todaysRuns = runs.filter(
      (run) => Date.parse(run.created_at) >= dailyRunAt,
    );
    const liveOrSuccessfulRun = todaysRuns.find(
      (run) => run.status !== "completed" || run.conclusion === "success",
    );

    if (liveOrSuccessfulRun) {
      console.log(
        `Daily video already has run ${liveOrSuccessfulRun.id} ` +
          `(${liveOrSuccessfulRun.status}/${liveOrSuccessfulRun.conclusion})`,
      );
      return;
    }

    if (todaysRuns.length >= MAX_RUNS_PER_DAY) {
      console.error(
        `Daily video has failed ${todaysRuns.length} times; stopping retries`,
      );
      return;
    }

    const dispatchUrl =
      `${API_ROOT}/repos/${repo}/actions/workflows/${workflow}/dispatches`;
    await githubRequest(dispatchUrl, env.GITHUB_TOKEN, {
      method: "POST",
      body: JSON.stringify({
        ref: env.GITHUB_REF,
        inputs: { mode: "catchup" },
      }),
    });

    console.log(
      `Dispatched ${env.GITHUB_WORKFLOW} fallback for ` +
        `${scheduledAt.toISOString().slice(0, 10)} at ` +
        `${scheduledAt.toISOString()}`,
    );
  },
};
