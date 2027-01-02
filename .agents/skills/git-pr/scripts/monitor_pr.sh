#!/usr/bin/env bash
# Polls PR <n> every 60s and prints one event line per state change; exits 0 on MERGED/CLOSED.
# Events: MERGED | CLOSED | BEHIND | DIRTY | CHECK_FAILED <run_id> <workflow> | CHECKS_GREEN
#         | NEW_THREAD <path|general> <first_author> <thread_id> <latest_comment_id> | NEW_REVIEW <state> <author> <review_id>
#         | THREADS_TRUNCATED (more than 100 review threads; printed once per run)
# Checks come from `gh run list` so the script works with tokens that lack the Checks read scope.
# Check, merge and review state persist in .scratch/pr-monitor-<n>.cursor so a re-arm does not replay them.
# Thread state does not: every arm re-emits unanswered threads, and a reply silences them.
set -u

pr=${1:?usage: monitor_pr.sh <pr-number>}
read -r owner name <<<"$(gh repo view --json owner,name --jq '"\(.owner.login) \(.name)"')"
[[ -n ${name:-} ]] || { echo "monitor_pr: cannot resolve owner/repo" >&2; exit 1; }
viewer=$(gh api user --jq .login) || { echo "monitor_pr: cannot resolve viewer" >&2; exit 1; }
cursor="$(git rev-parse --show-toplevel)/.scratch/pr-monitor-$pr.cursor"
mkdir -p "$(dirname "$cursor")"

last_checks="" last_merge="" seen_reviews=" "
# shellcheck source=/dev/null
[[ -f $cursor ]] && source "$cursor"
seen_threads=" " # after source: an old cursor may still carry seen_threads
save_cursor() { declare -p last_checks last_merge seen_reviews >"$cursor"; }
truncation_reported=""

# First 100 threads only; hasNextPage surfaces as THREADS_TRUNCATED so the gap is visible.
activity_query='query($owner:String!,$name:String!,$n:Int!){repository(owner:$owner,name:$name){pullRequest(number:$n){
  reviewThreads(first:100){pageInfo{hasNextPage} nodes{id isResolved opener:comments(first:1){nodes{path author{login}}} latest:comments(last:1){nodes{id author{login}}}}}
  reviews(last:20){nodes{id state author{login} body}}}}}'
# One line per item: <kind> <id> <tag> <author> [<first_author> <path>]; tag = latest comment id or review state.
activity_jq='.data.repository.pullRequest
  | (.reviewThreads.nodes[] | select(.isResolved | not)
      | "THREAD \(.id) \(.latest.nodes[0].id) \(.latest.nodes[0].author.login // "ghost") \(.opener.nodes[0].author.login // "ghost") \(.opener.nodes[0].path // "general")"),
    (.reviews.nodes[] | select(.body != "") | "REVIEW \(.id) \(.state) \(.author.login // "ghost")"),
    (select(.reviewThreads.pageInfo.hasNextPage) | "TRUNCATED")'

# Latest run per workflow, so a newer passing run supersedes an older failed one on the same sha.
checks_jq='group_by(.workflowDatabaseId) | map(max_by(.databaseId))
  | if length == 0 then ""
    elif any(.[]; .conclusion | IN("failure","timed_out","startup_failure","cancelled"))
      then [.[] | select(.conclusion | IN("failure","timed_out","startup_failure","cancelled"))
            | "CHECK_FAILED \(.databaseId) \(.workflowName)"] | join("\n")
    elif all(.[]; .status == "completed") then "CHECKS_GREEN"
    else "PENDING" end'

while true; do
  read -r state merge sha <<<"$(gh pr view "$pr" --json state,mergeStateStatus,headRefOid \
    --jq '"\(.state) \(.mergeStateStatus) \(.headRefOid)"' 2>/dev/null || true)"

  case ${state:-} in
    MERGED | CLOSED) echo "$state"; exit 0 ;;
    "") sleep 60; continue ;;
  esac

  # UNKNOWN is GitHub still computing; ignoring it stops BEHIND->UNKNOWN->BEHIND re-emitting.
  if [[ $merge != UNKNOWN && $merge != "$last_merge" ]]; then
    [[ $merge == BEHIND || $merge == DIRTY ]] && echo "$merge"
    last_merge=$merge
    save_cursor
  fi

  # Key on sha so a new push re-emits CHECKS_GREEN. Skip gh failures and empty run lists so a blip
  # doesn't reset the key and replay; PENDING (runs in flight) does reset it, so a failed rerun re-emits.
  if checks=$(gh run list --commit "$sha" --limit 100 \
    --json workflowDatabaseId,workflowName,databaseId,status,conclusion --jq "$checks_jq" 2>/dev/null) \
    && [[ -n $checks ]]; then
    if [[ "$sha|$checks" != "$last_checks" ]]; then
      [[ $checks != PENDING ]] && echo "$checks"
      last_checks="$sha|$checks"
      save_cursor
    fi
  fi

  while read -r kind id tag author first_author path; do
    [[ -z ${kind:-} || $author == "$viewer" ]] && continue
    case $kind in
      THREAD)
        # Keyed on the latest comment too, so a reviewer's new reply re-emits the thread.
        [[ $seen_threads == *" $id:$tag "* ]] && continue
        seen_threads+="$id:$tag "
        echo "NEW_THREAD $path $first_author $id $tag" ;;
      REVIEW)
        [[ $seen_reviews == *" $id "* ]] && continue
        seen_reviews+="$id "
        save_cursor
        echo "NEW_REVIEW $tag $author $id" ;;
      TRUNCATED)
        [[ -n $truncation_reported ]] && continue
        truncation_reported=1
        echo "THREADS_TRUNCATED" ;;
    esac
  done <<<"$(gh api graphql -F owner="$owner" -F name="$name" -F n="$pr" -f query="$activity_query" \
    --jq "$activity_jq" 2>/dev/null || true)"

  sleep 60
done
