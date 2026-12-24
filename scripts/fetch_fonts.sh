#!/usr/bin/env bash
# SETUP ONLY. Downloads the fonts used by the style library from the npm registry
# (@expo-google-fonts packages, Google Fonts under open licenses) into brand/fonts/.
# The app itself never uses the network. Run once: bash scripts/fetch_fonts.sh
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/brand/fonts"
mkdir -p "$OUT/licenses"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

# package  file-inside-package  output-name
FONTS=(
  "anton Anton_400Regular.ttf Anton-Regular.ttf"
  "bebas-neue BebasNeue_400Regular.ttf BebasNeue-Regular.ttf"
  "playfair-display PlayfairDisplay_700Bold.ttf PlayfairDisplay-Bold.ttf"
  "space-grotesk SpaceGrotesk_700Bold.ttf SpaceGrotesk-Bold.ttf"
  "fira-code FiraCode_700Bold.ttf FiraCode-Bold.ttf"
  "montserrat Montserrat_800ExtraBold.ttf Montserrat-ExtraBold.ttf"
  "oswald Oswald_700Bold.ttf Oswald-Bold.ttf"
  "dm-serif-display DMSerifDisplay_400Regular.ttf DMSerifDisplay-Regular.ttf"
  "righteous Righteous_400Regular.ttf Righteous-Regular.ttf"
  "plus-jakarta-sans PlusJakartaSans_800ExtraBold.ttf PlusJakartaSans-ExtraBold.ttf"
  "abril-fatface AbrilFatface_400Regular.ttf AbrilFatface-Regular.ttf"
  "archivo-black ArchivoBlack_400Regular.ttf ArchivoBlack-Regular.ttf"
  "bungee Bungee_400Regular.ttf Bungee-Regular.ttf"
  "fraunces Fraunces_800ExtraBold.ttf Fraunces-ExtraBold.ttf"
  "kanit Kanit_800ExtraBold.ttf Kanit-ExtraBold.ttf"
  "poppins Poppins_800ExtraBold.ttf Poppins-ExtraBold.ttf"
  "rubik Rubik_800ExtraBold.ttf Rubik-ExtraBold.ttf"
  "syne Syne_800ExtraBold.ttf Syne-ExtraBold.ttf"
  "unbounded Unbounded_800ExtraBold.ttf Unbounded-ExtraBold.ttf"
  "inter Inter_800ExtraBold.ttf Inter-ExtraBold.ttf"
  "inter Inter_400Regular.ttf Inter-Regular.ttf"
)

for entry in "${FONTS[@]}"; do
  read -r pkg src dst <<< "$entry"
  dir="$TMP/$pkg"
  if [ ! -d "$dir" ]; then
    mkdir -p "$dir"
    (cd "$dir" && npm pack "@expo-google-fonts/$pkg" >/dev/null 2>&1 && tar -xzf ./*.tgz)
  fi
  file="$(find "$dir" -name "$src" | head -1)"
  [ -n "$file" ] || { echo "missing $src in @expo-google-fonts/$pkg" >&2; exit 1; }
  cp "$file" "$OUT/$dst"
  lic="$(find "$dir" -iname 'LICENSE*' -o -iname 'OFL*' | head -1 || true)"
  [ -n "$lic" ] && cp "$lic" "$OUT/licenses/$pkg-LICENSE.txt" || true
  echo "$dst"
done
