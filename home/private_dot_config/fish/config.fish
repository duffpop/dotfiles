fish_add_path -g ~/.local/bin

if test -x /opt/homebrew/bin/brew
    /opt/homebrew/bin/brew shellenv fish | source
    set -gx HOMEBREW_BUNDLE_FILE_GLOBAL ~/.config/homebrew/Brewfile
end

export STARSHIP_CONFIG="$HOME/.config/starship.toml"

test -e {$HOME}/.iterm2_shell_integration.fish; and source {$HOME}/.iterm2_shell_integration.fish

test "$TERM" = xterm-ghostty; and test -e {$GHOSTTY_RESOURCES_DIR}/shell-integration/fish/vendor_conf.d/ghostty-shell-integration.fish; and source {$GHOSTTY_RESOURCES_DIR}/shell-integration/fish/vendor_conf.d/ghostty-shell-integration.fish

command -q mise; and mise activate fish | source

if status is-interactive

    ### Starship prompt ###
    if command -q starship
        function starship_transient_prompt_func
            starship module character
        end

        function starship_transient_rprompt_func
            starship module time
        end

        starship init fish | source
        enable_transience
    end
    ### End Starship prompt ###

    if command -q brew
        set HOMEBREW_COMMAND_NOT_FOUND_HANDLER (brew --repository)/Library/Homebrew/command-not-found/handler.fish
        if test -f $HOMEBREW_COMMAND_NOT_FOUND_HANDLER
            source $HOMEBREW_COMMAND_NOT_FOUND_HANDLER
        end
    end

    functions -q fzf_configure_bindings; and fzf_configure_bindings --directory=\cf

    command -q atuin; and atuin init fish --disable-up-arrow | source
end

# macOS: 1Password SSH agent (~/.1password/agent.sock is a chezmoi-managed
# symlink). Elsewhere keep whatever agent SSH forwarding / Coder provides.
if test (uname) = Darwin
    set -gx SSH_AUTH_SOCK ~/.1password/agent.sock
end

# Added by LM Studio CLI (lms)
fish_add_path -ga ~/.cache/lm-studio/bin

# Added by Windsurf
fish_add_path -g ~/.codeium/windsurf/bin

# Added by OrbStack: command-line tools and integration
# This won't be added again if you remove it.
source ~/.orbstack/shell/init.fish 2>/dev/null || :

# Machine-specific additions that shouldn't be in the repo.
test -f ~/.config/fish/local.fish; and source ~/.config/fish/local.fish
