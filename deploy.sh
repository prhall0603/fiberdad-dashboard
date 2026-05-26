#!/bin/bash
set -e

VM="paul@192.168.53.137"
REMOTE_DIR="~/fiberdad-dashboard"
BRANCH=$(git rev-parse --abbrev-ref HEAD)

echo "→ Deploying branch: $BRANCH"

echo "→ Removing legacy modules on VM..."
ssh $VM "rm -rf $REMOTE_DIR/calendar/"

echo "→ Syncing files to VM..."
rsync -av --exclude='.git' --exclude='venv' --exclude='fiberdad.db' \
  --exclude='__pycache__' --exclude='*.pyc' --exclude='.env' \
  --exclude='.superpowers' --exclude='.venv' \
  ~/projects/fiberdad-dashboard/ $VM:$REMOTE_DIR/

echo "→ Installing/updating dependencies..."
ssh $VM "cd $REMOTE_DIR && source venv/bin/activate && pip install -r requirements.txt -q"

echo "→ Restarting service..."
ssh $VM "echo 'Ncc1701d135' | sudo -S systemctl restart fiberdad-dashboard"

echo "→ Checking status..."
ssh $VM "echo 'Ncc1701d135' | sudo -S systemctl status fiberdad-dashboard --no-pager | head -5"

echo "✓ Deploy complete — https://dashboard.thefiberdad.com (branch: $BRANCH)"
