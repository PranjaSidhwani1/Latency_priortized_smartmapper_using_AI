"""
smartmapper_rnn.py
version 3.0

Smartmapper is a smart ETL tool for the purpose of mapping raw complex financial
datafiles to structured mappings corresponding to RiskSpan Inc. headers. The
application uses historical mapping data, string matching algorithms and
ML models to make a best-guess on mappings within the raw datafiles. In addition,
the fields within mapped columns are also mapped via fuzzy string matching.
"""


import pandas as pd
import MySQLdb as MySQL
import numpy as np
import logging
import json
import os
import instructor
import litellm
from instructor.retry import InstructorRetryException
from typing import List, Dict, Optional, Union
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.preprocessing import normalize
# from sentence_transformers import SentenceTransformer
import boto3
import time
from typing import List, Dict, Optional
from prompt import full_prompt
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# os.environ["AWS_ACCESS_KEY_ID"] = os.getenv("AWS_ACCESS_KEY_ID")
# os.environ["AWS_SECRET_ACCESS_KEY"] = os.getenv("AWS_SECRET_ACCESS_KEY")
# os.environ["AWS_REGION_NAME"] = os.getenv("AWS_REGION_NAME")

client = instructor.from_litellm(litellm.completion, mode=instructor.Mode.MD_JSON)
bedrock_client = boto3.client("bedrock-runtime", region_name="us-west-2")

start_time = time.time()

def parse_mapping_response(stream_text: str):
    try:
        json_start = stream_text.find("{")
        json_end = stream_text.rfind("}") + 1
        if json_start >= 0 and json_end > json_start:
            json_str = stream_text[json_start:json_end]
            data = json.loads(json_str)
            return data  # Should be a dict with "mapped_terms"
        else:
            print("Warning: Could not find valid JSON in response")
            return {"mapped_terms": {}}
    except json.JSONDecodeError as e:
        print(f"Error parsing JSON response: {e}")
        return {"mapped_terms": {}}

class Smartmapper:

    def __init__(self, base_path, company_id, use_map_history=True, threshold=85,is_bert=False):

        self.base_path = base_path
        self.company_id = company_id
        self.threshold = threshold
        # Unconfigured variables
        self.enum_map_history = None
        self.reverse_history = None
        self.map_history = None
        self.wordbank = None
        self.nicknames = None
        self.enum_wb = None
        self.filename = None
        self.data = None
        self.centralized_config = None
        self.mapping = {}
        self.enum_dict = {}
        self.raw_headers = {}
        self.rs_headers = {}
        self.identifier_map = {}
        self.example_df=None
        # self.bert_model=SentenceTransformer('./model/local_miniLM')
        self.bert_model=None
        self.is_bert=is_bert
        # Change this to false to test mapping without relying on map history
        self.use_map_history = use_map_history

        logging.info("Smartmapper object instantiated")

    # Load raw loan file
    def load_file(self, file_path, sheetname=0, encoding_cd="ISO-8859-1"):
        if file_path.endswith('.xlsx'):
            self.data = pd.read_excel(file_path, sheet_name=sheetname, keep_default_na=False)
        elif file_path.endswith('.csv'):
            f = open(file_path, 'rb')
            b = f.read(4)
            f.close()
            if b[0:1] == b'\xef':
                encoding_cd = "utf8"

            self.data = pd.read_csv(file_path, sep=',', encoding=encoding_cd)

        elif file_path.endswith('.xlsb'):
            self.data = pd.read_excel(file_path, sheetname, engine='pyxlsb', keep_default_na=False)
        else:
            raise Exception('Error: Reading file caused exception')

        self.filename = os.path.splitext(os.path.basename(file_path))[0]
        
        # Remove columns where all rows are empty
        empty_columns = self.data.columns[self.data.isna().all()].tolist()
        if empty_columns:
            print(f"Removing {len(empty_columns)} empty columns")
            self.data = self.data.drop(columns=empty_columns)
        
        self.raw_headers = self.data.columns

        logging.info("Raw file successfully loaded")

    def load_centralized_config(self):

        with open(os.path.join(self.base_path, 'support', 'centralized_config_creds.json'), 'r') as f:
            creds = json.loads(f.read())
        if 'LAKEDEV' in self.base_path or 'LAKTEST' in self.base_path:
            creds = creds['DEV_CREDS']
        else:
            creds = creds['PROD_CREDS']

        try:
            with MySQL.connect(
                    host=creds['host'],
                    user=creds['user'],
                    password=creds['pass'],
                    database=creds['db'],
                    port=creds['port']
            ) as conn:
                cs = conn.cursor()
                try:
                    cs.execute("select * from WL_CONFIG ")
                    cnames = [c[0] for c in cs.description]
                    df = pd.DataFrame(cs.fetchall(), columns=cnames)
                    cs.close()
                except:
                    cs.close()
        except AttributeError:
            with MySQL.connect(
                    host=creds['host'],
                    user=creds['user'],
                    password=creds['pass'],
                    database=creds['db'],
                    port=creds['port']
            ) as cs:
                try:
                    cs.execute("select * from WL_CONFIG ")
                    cnames = [c[0] for c in cs.description]
                    df = pd.DataFrame(cs.fetchall(), columns=cnames)
                    cs.close()
                except:
                    cs.close()

        df = df.loc[df['rs_ui_flag'].str.upper() == 'TRUE']
        self.centralized_config = df

    def load_enum_dict(self, row):
        if row['rs_is_enum'] != 'TRUE' or row['rs_ui_flag'] != 'TRUE':
            return
        try:
            field_enums = str(str(row['rs_enum_list']).split('||'))[1:-1].replace('\'', '').split('|')
            field_enum_dict = {e.split(',')[0].strip(): [e.split(',')[1].strip()] for e in field_enums}
            self.enum_dict[row['rs_display_name']] = field_enum_dict
            return
        except:
            return

    def import_enum_map_history(self):

        with open(os.path.join(self.base_path, 'support', 'enumMapHistory.json')) as json_file:
            self.enum_map_history = json.load(json_file)
        logging.info("Enum map History file successfully imported")

    def import_map_history(self):
        with open(os.path.join(self.base_path, 'support', 'mapHistory.json')) as json_file:
            self.map_history = json.load(json_file)
        logging.info("Map History file successfully imported")

    def import_rev_history(self):
        with open(os.path.join(self.base_path, 'support', 'reverseMapHistory.json')) as json_file:
            self.reverse_history = json.load(json_file)
        logging.info("Reverse Map History file successfully imported")

    # Checks if the mapping score is above set threshold levels
    def is_good_match(self, match):
        rtotal, rmax, _ = match
        return rmax > self.threshold

    def import_configs(self):
        self.import_map_history()
        self.import_enum_map_history()
        self.import_rev_history()
        self.load_centralized_config()

        self.centralized_config.apply(lambda row: self.load_enum_dict(row), axis=1)

        with open(os.path.join(self.base_path, 'support', 'enumerationBank.json'), 'r') as f:
            self.enum_wb = json.loads(f.read())
        for enum_field in self.enum_dict:
            if enum_field not in self.enum_wb:
                self.enum_wb[enum_field] = self.enum_dict[enum_field]
            else:
                for enum in self.enum_dict[enum_field]:
                    if enum not in self.enum_wb[enum_field]:
                        self.enum_wb[enum_field][enum] = self.enum_dict[enum_field][enum]
                    else:
                        comb_enums = list(set(self.enum_wb[enum_field][enum] + self.enum_dict[enum_field][enum]))
                        self.enum_wb[enum_field][enum] = comb_enums

        self.rs_headers = set(self.centralized_config['rs_display_name'])
        with open(os.path.join(self.base_path, 'support', 'wordbank.json'), 'r') as f:
            self.wordbank = json.loads(f.read())

        with open(os.path.join(self.base_path, 'support', 'nicknames.json'), 'r') as f:
            self.nicknames = json.loads(f.read())
        for h in self.rs_headers:
            if h not in self.nicknames:
                self.nicknames[h] = []

        for dname in set(self.centralized_config['rs_display_name']):
            self.identifier_map[dname] = self.centralized_config.loc[
                self.centralized_config['rs_display_name'] == dname]['rs_field_name'].iloc[0]

    def update_map_history(self, new_map_data, new_enum_map_data):
        if not self.company_id and self.map_history and self.enum_map_history:
            return

        # import mapping histories
        self.import_map_history()
        self.import_enum_map_history()
        self.import_rev_history()

        # generate new space for unseen company id
        if self.company_id not in self.map_history:
            self.map_history[self.company_id] = dict()

        if self.company_id not in self.reverse_history:
            self.reverse_history[self.company_id] = dict()

        # update 1 to 1 header mapping
        for raw_header, rs_header in new_map_data.items():

            # check for existing header mapping history
            prev_raw_mapping = self.reverse_history[self.company_id].get(rs_header)

            # different mapping occured
            if prev_raw_mapping != raw_header:
                self.reverse_history[self.company_id][rs_header] = raw_header
                self.map_history[self.company_id][raw_header] = rs_header
                self.map_history[self.company_id].pop(prev_raw_mapping, None)

            # mapping already exists
            else:
                continue

        # update enum mapping
        if self.company_id not in self.enum_map_history:
            self.enum_map_history[self.company_id] = dict()

        for rs_header, enum_map in new_enum_map_data.items():
            for raw_enum, rs_enum in enum_map.items():
                if rs_header in self.enum_map_history[self.company_id]:
                    self.enum_map_history[self.company_id][rs_header][raw_enum.upper()] = rs_enum
                else:
                    self.enum_map_history[self.company_id][rs_header] = {
                        raw_enum.upper(): rs_enum
                    }
        logging.info("Map history data successfully updated")

    # Export map history as json
    def export_map_history(self, header_export_path=None, enum_export_path=None, rev_export_path=None):
        if header_export_path is None:
            header_export_path = os.path.join(self.base_path, 'support', 'mapHistory.json')

        if enum_export_path is None:
            enum_export_path = os.path.join(self.base_path, 'support', 'enumMapHistory.json')

        if rev_export_path is None:
            rev_export_path = os.path.join(self.base_path, 'support', 'reverseHistory.json')

        with open(header_export_path, "w") as f:
            json.dump(self.map_history, f, indent=1)
            f.close()

        with open(enum_export_path, "w") as f:
            json.dump(self.enum_map_history, f, indent=1)
            f.close()

        with open(rev_export_path, "w") as f:
            json.dump(self.reverse_history, f, indent=1)
            f.close()

        logging.info("Map history successfully exported as %s" % header_export_path)
        logging.info("Enum map history successfully exported as %s" % enum_export_path)
        logging.info("Reverse Map history successfully exported as %s" % rev_export_path)


    def generate_embeddings(self, texts):
        # Use BERT model to generate embeddings
        embeddings_array = self.bert_model.encode(texts)
        normalized_embeddings = normalize(embeddings_array)
        return normalized_embeddings
    
    def calculate_embedding_similarity(self, raw_terms, rs_terms):
        print("Generating embeddings for raw terms...")
        raw_embeddings = self.generate_embeddings(raw_terms)
        
        print("Generating embeddings for RiskSpan terms...")
        rs_embeddings = self.generate_embeddings(rs_terms)
        
        # Calculate cosine similarity between all pairs
        similarity_matrix = cosine_similarity(raw_embeddings, rs_embeddings)

        for i in range (0,len(similarity_matrix)):
            for j in range (0,len(similarity_matrix[i])):
                if similarity_matrix[i][j]>1:
                    similarity_matrix[i][j]=1
        
        # Create mapping dictionary
        similarity_map = {}
        
        for i, raw_term in enumerate(raw_terms):
            # Get similarity scores for this raw term
            scores = similarity_matrix[i]
            
            # Create list of (rs_term, score) pairs
            term_similarities = [(rs_terms[j], float(scores[j])) for j in range(len(rs_terms))]
            
            # Sort by similarity score (descending)
            term_similarities.sort(key=lambda x: x[1], reverse=True)
            
            # Store in the mapping dictionary
            similarity_map[raw_term] = term_similarities
            
        return similarity_map

    # Apply tiered smart-mapping
    # 1. Check for previous company level mappings
    # 2. Apply fuzzy string matching
    # 3. Apply ML model predictions
    # 4. Apply mapping for enumerations
    def smartmap(self):

        output = dict()
        response = []

        # # IMPORTS HERE
        self.import_configs()

        valid_rs_terms = set(self.centralized_config[self.centralized_config['rs_ui_flag'].astype(str).str.upper() == 'TRUE']['rs_display_name'])
        
        # Ensure input is a list of non-empty strings and filter unmatched_rs
        input_data = {
            "unmatched_raw": list(set(self.raw_headers)),
            "unmatched_rs": list(set(term for term in self.rs_headers if term in valid_rs_terms))
        }

        
        # Initialize mappings dictionary
        self.mapping = {}
        
        # Check for previous company level mappings first

        if self.company_id in self.map_history and self.use_map_history:
            past_map = self.map_history[self.company_id]
            unmatched_raw = list(input_data["unmatched_raw"])
            unmatched_rs = list(input_data["unmatched_rs"])
            
            for raw_header in list(unmatched_raw):
                rs_header = past_map.get(raw_header)
                if rs_header and rs_header in unmatched_rs:
                    unmatched_rs.remove(rs_header)
                    unmatched_raw.remove(raw_header)
                    self.mapping[rs_header] = [raw_header, 100]
                    logging.debug("%s matched to %s with score %d" % (rs_header, raw_header, 100))
            
            # Update input_data with remaining unmatched terms
            input_data["unmatched_raw"] = unmatched_raw
            input_data["unmatched_rs"] = unmatched_rs

            if not unmatched_raw:
                print("All terms mapped from history")
                return {"mapped_terms": {v[0]: k for k, v in self.mapping.items()}}, None

        
        direct_mappings = {}
        terms_for_llm = []
        if self.is_bert and self.bert_model is not None:
            print("Calculating embedding-based similarities...")
            embedding_similarities = self.calculate_embedding_similarity(input_data["unmatched_raw"], input_data["unmatched_rs"])

            for raw_term, similarities in embedding_similarities.items():
                top = similarities[0]
                
            # Directly map terms with similarity > 0.9
            
            # Track which rs_terms are already used in direct mappings to remove them from LLM options
            used_rs_terms = set()
            
            for raw_term, similarities in embedding_similarities.items():
                top_match = similarities[0]  # Get the best match (term, score)
                if top_match[1] > 0.9:  # If similarity score > 0.9
                    rs_term = top_match[0]
                    direct_mappings[raw_term] = rs_term
                    used_rs_terms.add(rs_term)  # Mark this rs_term as used
                else:
                    terms_for_llm.append(raw_term)
            
            print(f"\nDirectly mapped {len(direct_mappings)} terms with similarity > 0.9")
            print(f"Sending {len(terms_for_llm)} terms to LLM")
        else:
            terms_for_llm = input_data["unmatched_raw"]
            used_rs_terms = set()
        
        # If all terms were directly mapped, skip LLM
        if not terms_for_llm:
            # Combine history mappings with direct mappings
            final_mappings = {v[0]: k for k, v in self.mapping.items()}
            final_mappings.update(direct_mappings)
            return {"mapped_terms": final_mappings}, None

        # Create remaining_rs_terms by removing used terms
        remaining_rs_terms = [rs_term for rs_term in input_data["unmatched_rs"] if rs_term not in used_rs_terms]
        print(f"Removed {len(used_rs_terms)} already mapped RS terms from LLM options")
        print(f"LLM will choose from {len(remaining_rs_terms)} remaining RS terms")

        # Read the descriptions from centralizedConfig_time_series.csv
        descriptions_df = pd.read_csv("centralizedConfig_time_series.csv")
        
        # Create a dictionary mapping rs_flat_name to rs_tooltip
        field_descriptions = {}
        for _, row in descriptions_df.iterrows():
            if pd.notna(row.get('rs_tooltip')) and pd.notna(row.get('rs_flat_name')):
                field_descriptions[row['rs_flat_name']] = row['rs_tooltip']
        
        # Create a formatted string with field descriptions for the prompt
        field_descriptions_text = ""
        for field in remaining_rs_terms:
            description = field_descriptions.get(field, "No description available")
            field_descriptions_text += f"- {field} - {description}\n"

        # Create a mapping of raw terms
        raw_terms_mapping = ""
        for term in terms_for_llm:
            raw_terms_mapping += f"- {term}\n"

        # Add sample data from input file
        sample_data = "\n#### Sample Data (First 5 rows):\n"
        sample_df = self.data.head(10)
        for term in terms_for_llm:
            if term in sample_df.columns:
                sample_values = sample_df[term].astype(str).tolist()
                sample_data += f"- {term}: {', '.join(sample_values)}\n"

        
        final_prompt = full_prompt.format(
            raw_terms_mapping=raw_terms_mapping,
            sample_data=sample_data,
            field_descriptions_text=field_descriptions_text
        )
        # Skip LLM call if all terms were directly mapped
        if len(terms_for_llm) > 0:
            # Prepare the request body for Bedrock
            body = json.dumps({
                "anthropic_version": "bedrock-2023-05-31",
                "max_tokens": 4096,
                "messages": [
                    {
                        "role": "user",
                        "content": f"""You are a financial advisor at a US-based product company with deep expertise in financial terminology, industry standards, and investment management. Your goal is to accurately map financial terms with relevance to the industry. You MUST provide a mapping for EVERY input term, even if the match is weak. Never skip any terms. Always include all raw terms in your response.

{final_prompt}

IMPORTANT: Your response must be a valid JSON object with the following structure:
{{
    \"mapped_terms\": {{
        \"raw_term\": \"mapped_rs_term\"
    }}
}}"""
                    }
                ]
            })

            print("Invoking Bedrock model for streaming response...")
            
            # Get streaming response from Bedrock
            start_time = time.time()
            response = bedrock_client.invoke_model_with_response_stream(
                modelId="",
                body=body
            )

            print("Starting to stream response...")
            stream = response.get("body")
            response_text = ""
            
            if stream:
                for event in stream:
                    chunk = event.get("chunk")
                    if chunk:
                        message = json.loads(chunk.get("bytes").decode())
                        if message["type"] == "content_block_delta":
                            delta_text = message["delta"]["text"] or ""
                            response_text += delta_text
                            print(delta_text, end="", flush=True)
                        elif message["type"] == "message_stop":
                            print("\n")
                
                llm_time = time.time() - start_time
                print(f"LLM streaming completed in {llm_time:.2f} seconds")
                
                # Use parse_mapping_response to parse and validate the response
                try:
                    mapping_response = parse_mapping_response(response_text)
                except Exception as e:
                    print(f"Error parsing response: {e}")
                    mapping_response = {"mapped_terms": {}}
            else:
                print("Warning: No response stream received")
                mapping_response = {"mapped_terms": {}}
            
            cm = None  # No completion metadata for streaming
        else:
            mapping_response = {"mapped_terms": {}}
            cm = None

        # Combine direct mappings with LLM mappings
        final_response = {
            "mapped_terms": {v[0]: k for k, v in self.mapping.items()}  # Start with history mappings
        }
        
        # Add direct mappings
        for raw_term, mapped_term in direct_mappings.items():
            if raw_term not in final_response["mapped_terms"]:  # Only add if not already mapped from history
                final_response["mapped_terms"][raw_term] = mapped_term

        # Add LLM-mapped terms
        for raw_term, mapped_term in mapping_response["mapped_terms"].items():
            if raw_term not in final_response["mapped_terms"]:  # Only add if not already mapped
                final_response["mapped_terms"][raw_term] = mapped_term
        
        print(f"Final response has {len(final_response['mapped_terms'])} mappings")
        history_mappings_count = len(self.mapping)
        direct_mappings_count = sum(1 for term in direct_mappings if term not in final_response["mapped_terms"])
        llm_mappings_count = sum(1 for term in mapping_response["mapped_terms"] if term not in final_response["mapped_terms"])
        print(f"- {history_mappings_count} from mapping history")
        print(f"- {direct_mappings_count} from direct embedding mapping (>0.8 similarity)")
        print(f"- {llm_mappings_count} from LLM")

        L=[]
        for key,value in final_response["mapped_terms"].items():
            a={'Name': key, 
               'Predicted': value, 
               'Probability': 100}
            L.append(a)
        
        output={}
        output["response"]=L       
        return output