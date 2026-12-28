# Sourced by the PreToolUse hooks that check Bash commands.
#
# hook_commands <hook input>: prints each command in the Bash call on its own line,
# without the keywords and variable assignments in front of it. Heredocs and comments
# are dropped, and quoted text becomes "_" unless it is one plain word, so text that
# only mentions a command, such as a commit message, doesn't count as running it.

hook_commands() {
  jq -r '
    (.tool_input.command // "")
    | gsub("\\\\\n"; " ")
    | gsub("(?<!<)<<-?[ \t]*[\"\u0027]?(?<tag>\\w+)[\"\u0027]?(?<rest>[^\n]*)(\n[^\n]*)*?\n[ \t]*\\k<tag>(?=[ \t]*(\n|\\)|$))"; " \(.rest)")
    | gsub("(?<sq>\u0027[^\u0027]*\u0027)|(?<dq>\"(\\\\[\\s\\S]|[^\"\\\\])*\")|(?<comment>(?<!\\S)#[^\n]*)";
        if .comment then ""
        else (.sq // .dq)[1:-1] | if test("^[\\w./~$@:=+-]+$") then . else "_" end
        end)
    | gsub("[0-9]*>&[0-9-]|&>>?"; " ")
    | split("[;&|\n()`]+"; null)[]
    | gsub("[ \t]+"; " ")
    | sub("^ ?((if|then|elif|else|while|until|do|!|\\{|time|command|exec|env|sudo|\\w+=[^ ]*) )*"; "")
    | sub(" $"; "")
    | select(length > 0)
  ' <<< "$1"
}
