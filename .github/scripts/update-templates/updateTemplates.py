import yaml, os, json, re
import xml.etree.ElementTree as ET

scriptDir = os.path.dirname(os.path.abspath(__file__))
repoRoot = os.path.dirname(os.path.dirname(os.path.dirname(scriptDir)))
issueTemplateDir = os.path.join(repoRoot, '.github', 'ISSUE_TEMPLATE')
modDescPath = os.path.join(repoRoot, 'modDesc.xml')
configPath = os.path.join(scriptDir, 'config.json')

# Gets the parent dict/list element for a given value.
def getDictWithValueRecursive(data, value : str) -> dict|list|None:
    if type(data) == dict:
        for k, d in data.items():
            if d == value:
                return data   
            ret = getDictWithValueRecursive(d, value)
            if ret:
                return ret
    elif type(data) == list:
        for d in data:
            if d == value:
                return data   
            ret = getDictWithValueRecursive(d, value)
            if ret:
                return ret

# Reads the current mod version from modDesc.xml.
def getModVersion() -> str|None:
    try:
        version = ET.parse(modDescPath).getroot().findtext('version')
    except Exception as e:
        print("Failed to read the mod version from " + modDescPath)
        print(e)
        return None
    return version.strip() if version else None

# Updates the possible cp and game versions
def updateTemplateFile(filename : str, config : dict) -> None:
    path = os.path.join(issueTemplateDir, filename)
    with open(path, 'r') as file:
        data = yaml.safe_load(file)

    item = getDictWithValueRecursive(data, "mod-version")
    if item:
        item["attributes"]["options"] = config["cp_versions"]
        item["attributes"]["default"] = len(config["cp_versions"]) - 1
    item = getDictWithValueRecursive(data, "game-version")
    if item:
        item["attributes"]["options"] = config["game_versions"]
        item["attributes"]["default"] = len(config["game_versions"]) - 1

    with open(path, 'w') as file:
        yaml.dump(data, file, indent=2, sort_keys=False, allow_unicode=True)

def main():
    with open(configPath, "r") as file:
        config = json.load(file)

        # The version currently in modDesc.xml is always the newest one, so it
        # does not have to be added to config.json manually on every release.
        version = getModVersion()
        if version and re.fullmatch(r"\d+(?:\.\d+)+", version) and not version in config["cp_versions"]:
            config["cp_versions"].append(version)
        for version in config["modhub_versions"]:
            if not version in config["cp_versions"]:
                config["cp_versions"].append(version)

        config["game_versions"].sort(key=lambda s: list(map(int, s.split('.'))))
        config["cp_versions"].sort(key=lambda s: list(map(int, s.split('.'))))
        for filename in os.listdir(issueTemplateDir):
            updateTemplateFile(filename, config)

if __name__ == "__main__":
    main()
