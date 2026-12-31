# other-hooks.jq — the hooks in a settings.json that are not Clade's.
#
#   jq --slurpfile clade configs/settings-hooks.json -f configs/other-hooks.jq settings.json
#
# Prints {event: [groups]}: every group that holds a hook of somebody else, with
# its matcher and without Clade's hooks. install.sh puts them back after Clade's
# own, uninstall.sh leaves them. Until 2026-12-31 the first replaced the whole
# `hooks` block and the second deleted it, whoever had written what was in it.
#
# Clade's is a command that runs one of its scripts under .claude/hooks/ or
# .claude/scripts/, whatever its arguments, event or timeout, and a prompt that
# begins as one of Clade's does. Both know every hook Clade has ever wired, so
# one it has retired still goes. Anything else is somebody else's: when in
# doubt a hook stays. tests/test-other-hooks.sh fails when a hook that Clade
# wires, or wired in a past commit, is taken for somebody else's.

# Taken out of settings-hooks.json: add the script's name here when you do that.
def retired_scripts: ["doc-align-check.sh", "frustration-trigger.sh"];

# How each prompt hook begins, those of today and of earlier versions.
def prompt_openings: [
  "Hook input: $ARGUMENTS\n\nStopping condition: the assistant may end its turn now",
  "[PreCompact State Checkpoint]\n\nContext compaction is about to happen.",
  "Return {\"ok\":true} if all user tasks are complete, {\"ok\":false,\"reason\":\"one line\"}",
  "RESPOND WITH ONLY VALID JSON — no preamble, no explanation, no markdown. Your entire response must be exactly one of: {\"ok\": true}",
  "Review the conversation transcript below. Determine if the assistant completed ALL tasks the user explicitly requested."
];

# The script a command runs, "" for a command of any other shape. The .claude
# folder is the one in the home directory: a project's own .claude/hooks/ may
# hold a script with the name of one of Clade's. `"…bash.exe"
# -c "exec …"` is what install.sh writes on Windows. Two commands in one line
# are not Clade's, even when the first is.
def script:
  (capture("\\A(?:\"[^\"]*\" -c \"exec )?(?:bash )?[\"']?(?:~|\\$HOME|\\$\\{HOME\\}|(?:/[^\\s;&|<>()`\"'/]+){1,2})/\\.claude/(?:hooks|scripts)/(?<name>[^\\s;&|<>()`\"'/]+)[^;&|<>()`\\n]*\\z")
   | .name) // "";

# Without the "" of a command of another shape, which would match every such command.
([$clade[0].hooks[][].hooks[].command | strings | script | select(. != "")] + retired_scripts) as $scripts
| def clades:
    if (.command | type) == "string" then (.command | script) as $name | $scripts | index([$name]) != null
    elif (.prompt | type) == "string" then .prompt as $prompt | any(prompt_openings[]; . as $opening | $prompt | startswith($opening))
    else false end;
  (.hooks | objects) // {}
| with_entries(.value |= [arrays[] | objects | select(.hooks | type == "array")
                          | .hooks |= [.[] | objects | select(clades | not)] | select(.hooks != [])])
| with_entries(select(.value != []))
