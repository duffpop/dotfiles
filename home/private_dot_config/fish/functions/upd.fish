function upd
    softwareupdate -i -a
    brew update && brew upgrade
    mise up --bump
end
