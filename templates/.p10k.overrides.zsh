() {
  # The checkout this file is linked from
  typeset -g RYANS_DOTFILES=${${(%):-%x}:A:h:h}
  [[ -e $RYANS_DOTFILES/.git ]] || RYANS_DOTFILES=$HOME/.dotFiles

  # Formatter for Git status.
  #
  # You can edit the function to customize how Git status looks.
  #
  # VCS_STATUS_* parameters are set by gitstatus plugin. See reference:
  # https://github.com/romkatv/gitstatus/blob/master/gitstatus.plugin.zsh.
  function ryans_git_formatter() {
    emulate -L zsh

    if [[ -n $P9K_CONTENT ]]; then
      # If P9K_CONTENT is not empty, use it. It's either "loading" or from vcs_info (not from
      # gitstatus plugin). VCS_STATUS_* parameters are not available in this case.
      typeset -g my_git_format=$P9K_CONTENT
      return
    fi

    local my_branch_color='%B%1F'  # bold & red foreground
    if (( $1 )); then
      # Styling for up-to-date Git status.
      local       meta='%f'   # default foreground
      local      clean='%2F'  # green foreground
    else
      # Styling for incomplete and stale Git status.
      local       meta='%f'  # default foreground
      local      clean='%f'  # default foreground
    fi

    local res
    local where  # branch or tag
    if [[ -n $VCS_STATUS_LOCAL_BRANCH ]]; then
      res+="${clean}${(g::)POWERLEVEL9K_VCS_BRANCH_ICON}"
      where=${(V)VCS_STATUS_LOCAL_BRANCH}
    elif [[ -n $VCS_STATUS_TAG ]]; then
      res+="${meta}#"
      where=${(V)VCS_STATUS_TAG}
    fi

    # If local branch name or tag is at most 32 characters long, show it in full.
    # Otherwise show the first 12 … the last 12.
    # Tip: To always show local branch name in full without truncation, delete the next line.
    (( $#where > 32 )) && where[13,-13]="…"

    res+="${my_branch_color}${where//\%/%%}"  # escape %

    # Display the current Git commit if there is no branch or tag.
    # Tip: To always display the current Git commit, remove `[[ -z $where ]] &&` from the next line.
    [[ -z $where ]] && res+="${meta}@${clean}${VCS_STATUS_COMMIT[1,8]}"
    [[ -n $VCS_STATUS_ACTION ]] && res+=" ${my_branch_color}(${VCS_STATUS_ACTION})"

    typeset -g ryans_git_format=$res
  }

  functions -M ryans_git_formatter 2>/dev/null

  typeset -g POWERLEVEL9K_VCS_CONTENT_EXPANSION='${$((ryans_git_formatter(1)))+${ryans_git_format}}'
  typeset -g POWERLEVEL9K_VCS_LOADING_CONTENT_EXPANSION='${$((ryans_git_formatter(0)))+${ryans_git_format}}'

  function prompt_arch() {
    p10k segment -f 208 -t "$(arch)"
  }

  # Shows when the dotfiles need attention, from any directory. Hidden when they
  # are committed, pushed and up to date.
  #
  #   !2  changed files      ⇡1  commits to push
  #   ?1  untracked files    ⇣3  commits bin/dotfiles-pull couldn't pull
  #
  # The branch is named when it isn't main, because nothing is pulled then.
  function prompt_dotfiles() {
    emulate -L zsh
    local line res
    local -i changed untracked ahead behind
    # No optional locks: this must never get in the way of a commit or a pull
    for line in ${(f)"$(command git --no-optional-locks -C $RYANS_DOTFILES status --porcelain=v2 --branch 2>/dev/null)"}; do
      case $line in
        '# branch.head main') ;;
        '# branch.head '*) res+=" ${${line#\# branch.head }//\%/%%}" ;;
        '# branch.ab '*) ahead=${${line#*+}% *} behind=${line##*-} ;;
        '#'*) ;;
        '?'*) untracked+=1 ;;
        *) changed+=1 ;;
      esac
    done
    (( changed )) && res+=" !$changed"
    (( untracked )) && res+=" ?$untracked"
    (( ahead )) && res+=" ⇡$ahead"
    (( behind )) && res+=" ⇣$behind"
    [[ -n $res ]] && p10k segment -f 178 -t "dotfiles$res"
  }

  typeset -g POWERLEVEL9K_RIGHT_PROMPT_ELEMENTS=(
    "$POWERLEVEL9K_RIGHT_PROMPT_ELEMENTS[@]" arch dotfiles
  )

  (( ! $+functions[p10k] )) || p10k reload
}
