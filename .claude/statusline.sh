#!/bin/bash
input=$(cat)

model=$(echo "$input" | jq -r '.model.display_name // "Unknown"')
effort=$(echo "$input" | jq -r '.effort.level // "N/A"')

printf '%s | Effort: %s\n' "$model" "$effort"
