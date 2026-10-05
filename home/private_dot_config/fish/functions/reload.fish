function reload --wraps='exec /opt/homebrew/bin/fish -l' --description 'alias reload=exec /opt/homebrew/bin/fish -l'
  exec /opt/homebrew/bin/fish -l $argv
        
end
