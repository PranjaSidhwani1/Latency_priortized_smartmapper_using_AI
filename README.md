# Smartmapper: Intelligent ETL Mapping Tool

## Overview

**Smartmapper** is an intelligent ETL (Extract, Transform, Load) tool designed to automate the mapping of raw, complex financial data files to structured formats. It leverages historical mapping data, fuzzy string matching, and machine learning (ML) models to provide best-guess mappings for both column headers and field values. The tool is especially useful for mapping new or unseen data files to standardized schemas, reducing manual effort and increasing mapping accuracy.

---

## Key Features

- **Historical Mapping Utilization:** Uses previous mapping history to quickly map known terms.
- **Fuzzy String Matching:** Applies string similarity algorithms to match terms that are not found in history.
- **ML/Embedding-based Matching:** Optionally uses BERT-based embeddings for semantic similarity between terms.
- **LLM Integration:** For ambiguous or unmatched terms, queries a Large Language Model (LLM) via AWS Bedrock for expert-level mapping suggestions.
- **Enumeration Mapping:** Handles mapping of enumerated (categorical) values using historical and fuzzy methods.
- **Configurable and Extensible:** Supports company-specific mapping histories and configurations.
- **Streaming LLM Responses:** Handles large prompt/response sizes and streams LLM output for efficiency.

---

## Main Components

### Classes

#### `MappingInput`

- **Purpose:** Data model for input to the mapping process.
- **Fields:**
  - `unmatched_raw`: List of raw column names to be mapped.
  - `unmatched_rs`: List of standard column names.

#### `SimpleMappingResponse`

- **Purpose:** Simple response model for mapping results.
- **Fields:**
  - `mapped_terms`: Dictionary mapping raw terms to mapped terms.

#### `MappedTerm`

- **Purpose:** Represents a single mapping with a confidence score.
- **Fields:**
  - `mt`: Mapped term.
  - `ct`: Confidence score (0 to 1).

#### `MappingResponse`

- **Purpose:** Validated response model for LLM-based mapping.
- **Fields:**
  - `mapped_terms`: Dictionary mapping raw terms to private terms.
- **Methods:**
  - `from_stream`: Parses streamed LLM responses into a `MappingResponse`.

#### `Smartmapper`

- **Purpose:** Main class encapsulating all mapping logic and state.
- **Key Methods:**
  - `__init__`: Initializes the Smartmapper with paths, company ID, and options.
  - `load_file`: Loads raw data files (CSV, XLSX, XLSB).
  - `import_configs`: Loads all necessary configuration and mapping history files.
  - `smartmap`: Main method to perform mapping using history, fuzzy matching, embeddings, and LLM.
  - `generate_embeddings`, `calculate_embedding_similarity`: For BERT-based semantic matching.
  - `update_map_history`, `export_map_history`: For maintaining and exporting mapping histories.

---

## How It Works

1. **Load Data:** Reads the raw data file and extracts column headers.
2. **Load Configurations:** Loads mapping history, enumeration banks, and centralized configuration from JSON and database sources.
3. **Mapping Process:**
   - **Step 1:** Checks for direct matches in company-specific mapping history.
   - **Step 2:** (Optional) Uses BERT embeddings to find high-confidence semantic matches.
   - **Step 3:** For remaining terms, constructs a detailed prompt (including field descriptions and sample data) and queries an LLM for expert mapping.
   - **Step 4:** Combines all mappings into a final result, including confidence scores and mapping sources.
4. **Export/Update History:** Optionally updates and exports mapping histories for future use.

---

## Usage Example

### If want to run from script

```bash
python smartmap_company_level_standalone.py <inputfile>
```

### If want to use from smartmapper.py:

```python
from smartmapper import Smartmapper

# Initialize Smartmapper
sm = Smartmapper(base_path="path/to/project", company_id="COMPANY_XYZ")

# Load a raw data file
sm.load_file("path/to/raw_data.xlsx")

# Run the smart mapping process
result = sm.smartmap()

# Output: result["response"] is a list of dicts with Name, Predicted, and Probability
print(result)
```

---

## Configuration Files

- `mapHistory.json`, `enumMapHistory.json`, `reverseMapHistory.json`: Store mapping histories.
- `centralized_config_creds.json`: Database credentials for centralized config.
- `enumerationBank.json`, `wordbank.json`, `nicknames.json`: Support files for mapping logic.
- `centralizedConfig_time_series.csv`: Contains field descriptions for prompt enrichment.

---

## Dependencies

- `pandas`, `numpy`
- `MySQLdb`
- `boto3`
- `scikit-learn`
- `instructor`, `litellm`
- `pydantic`
- `python-dotenv`
- (Optional) `sentence-transformers` for BERT-based embeddings

---

## Notes

- AWS credentials and Bedrock access are required for LLM integration.
- The tool is designed for extensibility and can be adapted for other domains with similar mapping needs.
- Logging is used for tracking progress and debugging.

---
