function nf --wraps='nvim /fish/config.fish' --wraps='nvim /Users/duff/.config//fish/config.fish' --description 'alias nf=nvim /Users/duff/.config//fish/config.fish'
  nvim ~/.config/fish/config.fish $argv
        
end
