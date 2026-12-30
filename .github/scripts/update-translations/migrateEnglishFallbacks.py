'''
	One-time migration script for the English translation fallback manifest.

	This script is NOT used by the update workflow or by updateTranslations.py.
	Run it manually from the repository root only when old translation files must be migrated to
	the manifest format, for example from origin/main or from another branch without a manifest.

	It scans the git history of config/MasterTranslations.xml once, updates outdated multi-word
	English defaults to the current English text, keeps single-word or empty entries as review,
	builds englishFallbacks.json and generates the status report.

	How to use it:
	  1. Restore the translation files to the old state, for example with:
	     git checkout origin/main -- translations/
	  2. Remove .github/scripts/update-translations/englishFallbacks.json.
	  3. Run: python .github/scripts/update-translations/migrateEnglishFallbacks.py
	  4. Run updateTranslations.py normally afterwards.

	The script refuses to run when englishFallbacks.json already exists.
	Dependencies: lxml with pip install.
'''
import os, sys, re, json, hashlib, subprocess
from lxml import etree as ET
seperator = "/"
workspaceDir = os.getcwd()
translationDir = workspaceDir + seperator + 'translations' + seperator # Dir where all translations files are stored.
newDirectory = workspaceDir + seperator + 'translations' + seperator  # Dir where all new translations files will be stored.
translationFilePrefix = "translation_" 
masterTranslationFile = workspaceDir + seperator +'config' + seperator + 'MasterTranslations.xml' # Developer setup file name.
scriptDirectory = workspaceDir + seperator + '.github' + seperator + 'scripts' + seperator + 'update-translations' + seperator
fallbackManifestFile = scriptDirectory + 'englishFallbacks.json'
translationStatusFile = scriptDirectory + 'translationStatus.json'
translationStatusMarkdownFile = workspaceDir + seperator + 'TRANSLATION_STATUS.md'

supportedLanguages = ["en", "de", "jp", "pl", "cz", "fr", 
                      "es", "ru", "it", "pt", "hu", "nl", 
                      "cs", "ct", "br", "tr", "ro", "kr",
                      "ea", "da", "fi", "no", "sv", "fc",
                      "uk", "vi", "id"]

languageNames = [
	"English", "German", "Japanese", "Polski", "Czech",	"French",
	"Spanish", "Russian", "Italiano", "Portuguese", "Hungarian", "Dutch",
	"Chinese Simplified", "Chinese Traditional", "Brazilian Portuguese", "Turkish", "Romanian", "Korean",
	"Spanish LA", "Danish", "Finnish", "Norwegian", "Swedish", "Canadian French", 
	"Ukrainian", "Vietnamese", "Indonesian"
]
translationText = "{} translation"

# Replaces '\n' or/and '\r' with the xml special key: '&#xA;' to avoid formatting bugs.
def filter(string):
	string = re.sub(r"<\?.+\?>", "", string) # Removes the xml declaration.
	regex = "((?<=((=\")))[^\"]+(?<!\"))"
	matches = re.finditer(regex, string)
	for matchNum, match in reversed(list(enumerate(matches, start = 1))):
		s = re.sub("\n\r", "&#xA;", match.group())
		s = re.sub("\n", "&#xA;", s)
		s = re.sub("\r", "&#xA;", s)
		s = re.sub("&#10;", "&#xA;", s)
		string = string[:match.start()] + s + string[match.end():]
	return string

# Hash of the English text an untranslated entry shows.
def englishHash(text):
	return hashlib.sha1(text.encode("utf-8")).hexdigest()

# Compares texts independent of line breaks and extra spaces, older copies of English texts only differ there.
def normalizeWhitespace(text):
	return re.sub(r"\s+", " ", text).strip()

# Only multi-word texts are treated as safe English placeholders. Single words like "manual" or "General"
# can be real translations in some languages, so they are kept and reported as "same as English" instead.
def isConfidentEnglishPlaceholder(text):
	normalized = normalizeWhitespace(text)
	return normalized != "" and len(normalized.split(" ")) > 1

# Loads the developer setup.
# - Decides which texts are still valid and allowed.
# - Adds category comments for visibility.
# - New developer texts are automatically added to the other languages, with the default of english.
def loadMasterTranslations():
	categories = {}
	
	string = open(masterTranslationFile, encoding="utf-8").read()
 
	string = re.sub(r"<\?.+\?>", "", string)	# Removes the xml declaration.
	root = ET.fromstring(string)
	# Loads all translation sorted by their category, which are just comments in the separate translation files.
	for category in root.iter('Category'):
		categories[category.attrib['name']] = {}
		for entry in category.iter('Translation'):
			categories[category.attrib['name']][entry.attrib['name']] = {}
			for e in entry.iter('Text'):
				# Tabs are removed when the translation files are written, so remove them here as well.
				text = e.text.replace("\t", "") if e.text is not None else e.text
				categories[category.attrib['name']][entry.attrib['name']][e.attrib['language']] = text
	return categories
    
# Goes trough all master translations and adds languages content form the translation_xx.xml files.
def loadTranslationFiles(categories):
	allLanguages = []
	# Goes through all language translation files. 
	for filename in os.listdir(translationDir):
		f = translationDir + filename
		if os.path.isfile(f) and filename.startswith(translationFilePrefix) and filename.endswith(".xml"):
			print("Loading file: " + f)
			try:
				string = open(translationDir + filename, encoding="utf-8").read()
				#string = string.replace("\n"," &#xA; ")
				string = filter(string)			
				subRoot = ET.fromstring(string)[0]
				# Cuts the name from the filename: "translation_en.xml" -> "en"
				language = filename.split("_")[1][:-4]
				for entry in subRoot.iter('text'):
					for item in categories.values(): 
						if entry.attrib['name'] in item:
							# If the translation is not defined in the master translation under "<Text language=name>...<\\Text>", then add it here.
							if not language in item[entry.attrib['name']]:
								item[entry.attrib['name']][language] = entry.attrib['text']
				allLanguages.append(language)
			except Exception as e:
				print("Failed to load translation file: " + f)
				print(e)
				sys.exit(0)
	
	return categories, allLanguages

# Writes one compact JSON line per key to keep the manifest small and diffs readable.
def formatManifestSection(name, section):
	lines = []
	for key in sorted(section):
		lines.append(json.dumps(key, ensure_ascii=False) + ":" + json.dumps(section[key], ensure_ascii=False, separators=(",", ":"), sort_keys=True))
	if not lines:
		return json.dumps(name) + ":{}"
	return json.dumps(name) + ":{\n" + ",\n".join(lines) + "\n}"

# Saves the manifest with the hashes and languages of the current English placeholders and review entries.
def saveFallbackManifest(fallbacks, review):
	for data in list(fallbacks.values()) + list(review.values()):
		data["languages"].sort(key=supportedLanguages.index)
	with open(fallbackManifestFile, "w", encoding="utf-8", newline="\n") as manifestFile:
		manifestFile.write("{\n")
		manifestFile.write('"version":2,\n')
		manifestFile.write(formatManifestSection("fallbacks", fallbacks) + ",\n")
		manifestFile.write(formatManifestSection("review", review) + "\n")
		manifestFile.write("}\n")

# Reads all English texts the master file ever had from its git history.
# Used once to find English defaults that were copied by older versions of this script and went stale.
def loadHistoricalEnglishTexts():
	historical = {}
	try:
		revisions = subprocess.check_output(
			["git", "log", "--format=%H", "--", "config/MasterTranslations.xml"],
			cwd=workspaceDir, stderr=subprocess.DEVNULL, text=True).split()
	except Exception as e:
		print("Could not read the master translation history: " + str(e))
		return historical
	translationRegex = re.compile(r'<Translation\s+name="([^"]+)"[^>]*>(.*?)</Translation>', re.S)
	englishRegex = re.compile(r'<Text\s+language="en"[^>]*>(.*?)</Text>', re.S)
	for revision in revisions:
		try:
			content = subprocess.check_output(
				["git", "show", revision + ":config/MasterTranslations.xml"],
				cwd=workspaceDir, stderr=subprocess.DEVNULL).decode("utf-8", "replace")
		except Exception:
			continue
		for match in translationRegex.finditer(content):
			english = englishRegex.search(match.group(2))
			if english:
				value = english.group(1)
				cdata = re.match(r'\s*<!\[CDATA\[(.*?)\]\]>\s*$', value, re.S)
				value = cdata.group(1) if cdata else value.strip()
				historical.setdefault(match.group(1), set()).add(normalizeWhitespace(value))
	return historical

# Saves the per language translation status as JSON and Markdown and prints the Markdown table.
def saveTranslationStatus(status, totalKeys):
	payload = {
		"totalTranslatableKeys": totalKeys,
		"languages": status
	}
	with open(translationStatusFile, "w", encoding="utf-8", newline="\n") as statusFile:
		json.dump(payload, statusFile, ensure_ascii=False, indent="\t")
		statusFile.write("\n")
	lines = [
		"# Translation status",
		"",
		"Total translatable keys: " + str(totalKeys) + " (keys with empty English text are excluded).",
		"",
		"| Language | Code | Translated | Missing (English fallback) | Same as English (review) | Total |",
		"| --- | --- | ---: | ---: | ---: | ---: |"
	]
	for language, data in status.items():
		lines.append("| " + data["name"] + " | " + language + " | "
			+ str(data["translated"]) + " (" + str(data["translatedPercent"]) + "%) | "
			+ str(data["missing"]) + " (" + str(data["missingPercent"]) + "%) | "
			+ str(data["sameAsEnglish"]) + " (" + str(data["sameAsEnglishPercent"]) + "%) | "
			+ str(data["total"]) + " |")
	markdown = "\n".join(lines) + "\n"
	with open(translationStatusMarkdownFile, "w", encoding="utf-8", newline="\n") as statusFile:
		statusFile.write(markdown)
	summaryFile = os.environ.get("GITHUB_STEP_SUMMARY")
	if summaryFile:
		with open(summaryFile, "a", encoding="utf-8") as stepSummary:
			stepSummary.write(markdown)
	print(markdown)

# Generates the new translation files for all languages, based on the translation setup by the master file and the user translations in the translation_xx.xml files.
# Missing translation texts for languages other than english get the english text defined in the master file, tracked as untranslated in the fallback manifest.
# Untranslated entries follow the English master text. Entries changed by a translator are kept as real translations.
def saveLanguageFiles():
	if os.path.isfile(fallbackManifestFile):
		print("Fallback manifest already exists: " + fallbackManifestFile)
		print("This script is only for the one-time migration. Move the manifest and restore the old translation files first.")
		sys.exit(1)
	masterCategories = loadMasterTranslations()
	# Languages that are defined explicitly in the master file, these always win and are never treated as untranslated.
	explicitLanguages = {name: set(data.keys()) for category in masterCategories.values() for name, data in category.items()}
	categories, allLanguages = loadTranslationFiles(masterCategories)
	fallbacks = None
	reviewEntries = {}
	cleanupOutdatedEnglish = True
	print("Scanning the master translation history once for the one-time migration.")
	historicalEnglish = loadHistoricalEnglishTexts()
	newFallbacks = {}
	newReview = {}
	status = {}
	totalTranslatableKeys = 0
	updatedOutdatedDefaults = 0
	updatedUntranslated = 0
	for index, curLanguage in enumerate(supportedLanguages):
		# Creates a xml file for the language, for example: br -> tanslation_br.xml
		filename = newDirectory + translationFilePrefix + curLanguage + ".xml"
		# Base structure by giants needed.
		r = ET.Element("l10n")
		c = ET.Element("texts")
		r.append(c)  
		c.append(ET.Comment(translationText.format(languageNames[index])))
		translatedCount = 0
		missingCount = 0
		sameAsEnglishCount = 0
		for category, entry in categories.items():
			# Adds the comments at the top of the blocks.
			c.append(ET.Comment(""))
			c.append(ET.Comment(category))
			c.append(ET.Comment(""))
			for name, data in entry.items():
				enText = data.get("en")
				translatable = enText is not None and normalizeWhitespace(enText) != ""
				if curLanguage == "en":
					text = enText if enText is not None else ""
					if translatable:
						totalTranslatableKeys += 1
						translatedCount += 1
				elif not translatable:
					# Empty English keys are not translatable, keep the existing text and do not track them.
					text = data.get(curLanguage)
					if text is None:
						text = enText if enText is not None else ""
				elif curLanguage in explicitLanguages.get(name, set()):
					# Translation defined in the master file, this always wins and is never a placeholder.
					text = data[curLanguage]
					translatedCount += 1
				else:
					fileText = data.get(curLanguage)
					tracked = fallbacks.get(name) if fallbacks is not None else None
					trackedLanguage = tracked is not None and curLanguage in tracked.get("languages", [])
					review = reviewEntries.get(name)
					reviewLanguage = review is not None and curLanguage in review.get("languages", [])
					isPlaceholder = False
					isReview = False
					if fileText is None or normalizeWhitespace(fileText) == "":
						# No translation yet, store the English master text and track it as untranslated.
						text = enText
						isPlaceholder = True
					elif trackedLanguage:
						if tracked.get("hash") == englishHash(fileText):
							# Placeholder was not edited by a translator, so follow the current English master text.
							text = enText
							if text != fileText:
								updatedUntranslated += 1
							isPlaceholder = True
						else:
							# Text was changed by a translator, keep it as a real translation.
							text = fileText
					elif reviewLanguage and review.get("hash") == englishHash(fileText):
						# Ambiguous single-word entry, keep it untouched and still report it as review.
						text = fileText
						isReview = True
					else:
						text = fileText
						historicalMatch = cleanupOutdatedEnglish and normalizeWhitespace(fileText) in historicalEnglish.get(name, set())
						if cleanupOutdatedEnglish and isConfidentEnglishPlaceholder(fileText):
							if normalizeWhitespace(fileText) == normalizeWhitespace(enText):
								# Multi-word English text copied by an older script version.
								text = enText
								isPlaceholder = True
							elif historicalMatch:
								# Outdated English default from an older master revision.
								text = enText
								isPlaceholder = True
								updatedOutdatedDefaults += 1
						elif historicalMatch and normalizeWhitespace(fileText) != normalizeWhitespace(enText):
							# Single-word old English text, could also be a real translation (e.g. "General").
							# Keep it untouched and report it for review instead of overwriting it.
							isReview = True
					if isPlaceholder:
						fallback = newFallbacks.setdefault(name, {"hash": englishHash(enText), "languages": []})
						if curLanguage not in fallback["languages"]:
							fallback["languages"].append(curLanguage)
						missingCount += 1
					elif isReview or normalizeWhitespace(text) == normalizeWhitespace(enText):
						# Identical to English and not tracked, for example a single word like "manual".
						sameAsEnglishCount += 1
						if isReview:
							reviewEntry = newReview.setdefault(name, {"hash": englishHash(text), "languages": []})
							if curLanguage not in reviewEntry["languages"]:
								reviewEntry["languages"].append(curLanguage)
					else:
						translatedCount += 1
				# Adds the translation xml element: <text name=name text=text \\>, as defined by giants.
				e = ET.Element("text")
				e.set("name", name)
				e.set("text", text)
				c.append(e)
		if curLanguage != "en":
			total = translatedCount + missingCount + sameAsEnglishCount
			status[curLanguage] = {
				"name": languageNames[index],
				"translated": translatedCount,
				"translatedPercent": round(translatedCount * 100.0 / total, 1) if total else 0.0,
				"missing": missingCount,
				"missingPercent": round(missingCount * 100.0 / total, 1) if total else 0.0,
				"sameAsEnglish": sameAsEnglishCount,
				"sameAsEnglishPercent": round(sameAsEnglishCount * 100.0 / total, 1) if total else 0.0,
				"total": total
			}
		if os.path.isfile(filename):
			os.remove(filename)
		xml_object = ET.tostring(r,
                            pretty_print=True,
                            xml_declaration=True,
                            encoding='UTF-8',
                            method='xml')
		xml_object = xml_object.decode('utf-8')
		xml_object = re.sub("&#10;", "\n", xml_object) # Another hack, to keep the correct formatting.
		xml_object = re.sub("&#9;", "", xml_object) # Another hack, to remove tabs in the file.
		with open(filename, "wb") as writter: 
			writter.write(xml_object.encode('utf-8'))
	# English is fully translated by definition, put it first in the status report.
	status = {"en": {
		"name": languageNames[0],
		"translated": totalTranslatableKeys,
		"translatedPercent": 100.0 if totalTranslatableKeys else 0.0,
		"missing": 0,
		"missingPercent": 0.0,
		"sameAsEnglish": 0,
		"sameAsEnglishPercent": 0.0,
		"total": totalTranslatableKeys
	}, **status}
	saveFallbackManifest(newFallbacks, newReview)
	saveTranslationStatus(status, totalTranslatableKeys)
	placeholderCount = sum(len(data["languages"]) for data in newFallbacks.values())
	reviewCount = sum(len(data["languages"]) for data in newReview.values())
	print("Updated " + str(updatedOutdatedDefaults) + " outdated English defaults to the current master text.")
	print("Updated " + str(updatedUntranslated) + " untranslated entries after master changes.")
	print("Saved " + str(placeholderCount) + " untranslated entries for " + str(len(newFallbacks)) + " keys and " + str(reviewCount) + " review entries to " + fallbackManifestFile)
  

if __name__ == "__main__":
	saveLanguageFiles()
