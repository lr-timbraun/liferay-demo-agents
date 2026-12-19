// Sets an issue's Status in the LDA Roadmap (GitHub Project #2) from how it was closed, and adds the matching label
// (#58). Used by .github/workflows/roadmap-status.yml (issues closed or reopened) and by close-issues.yml, whose closes
// don't trigger other workflows. The default token can't write to a user-owned project, so the Status update needs
// the ROADMAP_TOKEN secret; without it, the update is skipped with a warning.

const PROJECT_ID = 'PVT_kwHOCU-E6M4Bui1R';
const STATUS_FIELD_ID = 'PVTSSF_lAHOCU-E6M4Bui1Rzhsm2hU';
const STATUS = {
  Todo: 'f75ad846',
  Done: '98236657',
  Duplicate: '81d07af7',
  "Won't Fix": '405e682f',
  Invalid: 'c1c3f7d4',
};

// [Status, label to add or null] for an issue event.
function statusFor(action, stateReason, labels) {
  if (action === 'reopened') return ['Todo', null];
  // GitHub's "duplicate" close reason, or "not planned" with the duplicate label (CONTRIBUTING, Closing issues)
  if (stateReason === 'duplicate') return ['Duplicate', 'duplicate'];
  if (stateReason === 'not_planned') {
    if (labels.includes('duplicate')) return ['Duplicate', null];
    if (labels.includes('invalid')) return ['Invalid', null];
    return ["Won't Fix", 'wontfix'];
  }
  return ['Done', null];
}

async function findItem(projectClient, owner, repo, number) {
  const result = await projectClient.graphql(
    `query($owner: String!, $repo: String!, $number: Int!) {
      repository(owner: $owner, name: $repo) {
        issue(number: $number) { projectItems(first: 50) { nodes { id project { id } } } }
      }
    }`,
    { owner, repo, number },
  );
  const items = result.repository.issue.projectItems.nodes;
  const item = items.find((node) => node.project.id === PROJECT_ID);
  return item ? item.id : null;
}

async function setStatus(projectClient, itemId, status) {
  await projectClient.graphql(
    `mutation($project: ID!, $item: ID!, $field: ID!, $option: String!) {
      updateProjectV2ItemFieldValue(input: {
        projectId: $project, itemId: $item, fieldId: $field, value: { singleSelectOptionId: $option }
      }) { projectV2Item { id } }
    }`,
    { project: PROJECT_ID, item: itemId, field: STATUS_FIELD_ID, option: STATUS[status] },
  );
}

// github: the default-token client (labels); getOctokit, core, context: from actions/github-script.
async function update({ github, getOctokit, core, context, number, action, stateReason, labels }) {
  const [status, label] = statusFor(action, stateReason, labels);
  if (label && !labels.includes(label)) {
    await github.rest.issues.addLabels({ ...context.repo, issue_number: number, labels: [label] });
    core.info(`#${number}: added the label ${label}`);
  }
  const token = process.env.ROADMAP_TOKEN;
  if (!token) {
    core.warning(`#${number}: ROADMAP_TOKEN is not set, so the Roadmap Status stays as it is (should be ${status})`);
    return;
  }
  const projectClient = getOctokit(token);
  const itemId = await findItem(projectClient, context.repo.owner, context.repo.repo, number);
  if (!itemId) {
    core.info(`#${number} is not in the LDA Roadmap`);
    return;
  }
  await setStatus(projectClient, itemId, status);
  core.info(`#${number}: Roadmap Status set to ${status}`);
}

module.exports = { statusFor, update, PROJECT_ID, STATUS_FIELD_ID, STATUS };
