import config


def select_accounts(stage: str):
    sel = config.STAGES[stage]["accounts"]
    if sel == "all":
        return list(config.ACCOUNTS)
    return [a for a in config.ACCOUNTS if a["name"] in sel]
