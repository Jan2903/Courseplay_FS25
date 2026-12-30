'''
	Automatically applies translation based on the master translation file.
	Translation that are removed there, will be removed in all the others files.
	Translation that are added there, will be added in all the others with the given text or the english text by default.

	The game has no English fallback per key, so untranslated entries still show the English master text.
	To keep them from becoming sticky, untranslated entries are tracked in englishFallbacks.json (outside the
	translation files, which stay in the standard Giants format). The manifest stores one hash of the English
	text per key and the languages that currently show this English placeholder. When the English master text
	changes, the placeholder is updated to the new English text. If a translator changes the text, the hash no
	longer matches and the entry is kept as a real translation.
	Single-word or empty entries are never treated as English placeholders, they are kept and reported as
	"same as English" for review. Keys with empty English text are not translatable and are ignored.
	A translation status report is generated in translationStatus.json and TRANSLATION_STATUS.md.
	The one-time migration of old English defaults is not part of this script. The manifest is kept in the
	repository and must exist; a missing or invalid manifest stops the script.

	The master translations will be used in case of a conflict between master and sub translation files.
	This means translations defined in the master file can only be changed there.
	
	Dependencies: lxml with pip install.
'''
import os, sys, re, json, hashlib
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

# Loads the manifest with the English placeholder hashes and languages.
# The manifest is maintained in the repository, so a missing or invalid manifest stops the script.
def loadFallbackManifest():
	if not os.path.isfile(fallbackManifestFile):
		print("Fallback manifest not found: " + fallbackManifestFile)
		sys.exit(1)
	try:
		with open(fallbackManifestFile, encoding="utf-8") as manifestFile:
			manifest = json.load(manifestFile)
	except Exception as e:
		print("Failed to load fallback manifest: " + fallbackManifestFile)
		print(e)
		sys.exit(1)
	if not isinstance(manifest, dict) or manifest.get("version") != 2 or not isinstance(manifest.get("fallbacks"), dict) or not isinstance(manifest.get("review", {}), dict):
		print("Invalid fallback manifest format: " + fallbackManifestFile)
		sys.exit(1)
	return {"fallbacks": manifest["fallbacks"], "review": manifest.get("review", {})}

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
	masterCategories = loadMasterTranslations()
	# Languages that are defined explicitly in the master file, these always win and are never treated as untranslated.
	explicitLanguages = {name: set(data.keys()) for category in masterCategories.values() for name, data in category.items()}
	categories, allLanguages = loadTranslationFiles(masterCategories)
	manifest = loadFallbackManifest()
	fallbacks = manifest["fallbacks"]
	reviewEntries = manifest["review"]
	newFallbacks = {}
	newReview = {}
	status = {}
	totalTranslatableKeys = 0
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
					tracked = fallbacks.get(name)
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
	print("Updated " + str(updatedUntranslated) + " untranslated entries after master changes.")
	print("Saved " + str(placeholderCount) + " untranslated entries for " + str(len(newFallbacks)) + " keys and " + str(reviewCount) + " review entries to " + fallbackManifestFile)
  

if __name__ == "__main__":
	saveLanguageFiles()
