#!/usr/bin/env python3
"""
Git sync script - Pull latest changes and push new changes
"""
import subprocess
import sys
import os

os.chdir(r'c:\Users\IT\Documents\GitHub\Face-Recognition-Attendance-System.worktrees\agents-project-execution-guide')

def run_cmd(cmd, description):
    """Run a git command and return output"""
    print(f"\n{'='*60}")
    print(f"📌 {description}")
    print(f"{'='*60}")
    print(f"$ {cmd}\n")
    try:
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True, check=False)
        print(result.stdout)
        if result.stderr:
            print("STDERR:", result.stderr)
        return result.returncode == 0, result.stdout
    except Exception as e:
        print(f"❌ Error: {e}")
        return False, str(e)

# 1. Check git status
print("\n🔍 STEP 1: Checking repository status...")
success, output = run_cmd("git status", "Current git status")

# 2. Show remotes
run_cmd("git remote -v", "Remote repositories")

# 3. Show current branch
run_cmd("git branch -v", "Current branch")

# 4. Fetch latest from remote
print("\n⬇️ STEP 2: Fetching latest changes from remote...")
run_cmd("git fetch --all", "Fetch all remotes")

# 5. Show changes ahead/behind
print("\n📊 STEP 3: Checking sync status...")
success, output = run_cmd("git rev-list --left-right --count HEAD...@{u}", "Commits ahead/behind")
if success and output.strip():
    parts = output.strip().split()
    if len(parts) == 2:
        ahead, behind = parts
        print(f"\n📈 Ahead: {ahead} commits")
        print(f"📉 Behind: {behind} commits")
        
        if behind != "0":
            print(f"\n🔄 STEP 4: Pulling changes (rebasing)...")
            run_cmd("git pull --rebase", "Pull and rebase")
        
        if ahead != "0":
            print(f"\n⬆️ STEP 5: Pushing {ahead} commit(s)...")
            run_cmd("git push", "Push commits")

# 6. Final status
print("\n✅ STEP 6: Final status check...")
run_cmd("git status", "Final status")
run_cmd("git log --oneline -5", "Latest 5 commits")

print("\n" + "="*60)
print("✅ Git sync completed successfully!")
print("="*60)