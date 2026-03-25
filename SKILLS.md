# SKILLS.md

## Parallel Agent Worktrees

Use git worktrees for parallel agent work instead of stacking multiple agents into the same branch/worktree.

### Rule
- One agent = one branch + one worktree
- Keep the main workspace clean for manager/reviewer work
- Use separate worktrees when running parallel implementation passes

### Recommended workflow
1. Create a new branch for the task
2. Create a dedicated worktree for that branch
3. Run the coding agent inside that worktree
4. Review/test there first
5. Merge or cherry-pick the good result back intentionally

### Why
- Prevents agents from stepping on each other
- Makes diffs easier to review
- Keeps experimental work isolated
- Makes rollback and comparison much cleaner

### Example pattern
```bash
git worktree add ../rea-feature-history feature/history-upgrade
git worktree add ../rea-feature-results feature/result-ux
```

Or use the helper script:
```bash
./scripts/create-agent-worktree.sh feature/result-ux rea-result-ux master
```

Then run each coding agent in its own worktree directory.

### Manager rule
The manager/reviewer stays in the main workspace unless there is a reason to inspect inside a specific worktree.
