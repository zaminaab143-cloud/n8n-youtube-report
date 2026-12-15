#!/usr/bin/env bash
# Termux phone cleaner — safe cleanup so Termux runs smoothly.
# Does NOT delete your photos, WhatsApp, or user files. Only caches/temp.
set -e
echo "== JARVIS phone cleaner =="
echo "Storage before:"; df -h ~ | tail -1

echo ">> Cleaning Termux package cache..."
pkg clean -y 2>/dev/null || true

echo ">> Clearing Termux temp/cache (safe)..."
rm -rf ~/.cache/* /data/data/com.termux/cache/* 2>/dev/null || true
rm -rf ~/hermes-agent/.cache 2>/dev/null || true

echo ">> Removing old downloads in Termux (safe)..."
rm -f ~/downloads/*.deb ~/downloads/*.apk 2>/dev/null || true

echo ">> Storage after:"; df -h ~ | tail -1
echo
echo "Done. Now do the Android steps in PHONE_CLEAN.md (clear other apps' cache + disable bloatware)."
echo "Then restart the phone once — Termux will feel faster."
