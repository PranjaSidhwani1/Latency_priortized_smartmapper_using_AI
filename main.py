import os
import json
import time
from datetime import datetime
from smartmapper_pranjay import Smartmapper, timing_info
import re
import pandas as pd

def get_simple(path):
    with open(path, "r", encoding="utf-8") as file:
        json_input = json.load(file)
    
    mapping_dict = {}
    
    for field in json_input.get("fields", []):
        flat_name = field.get("FlatName", "").strip()
        rs_flat_name = field.get("name", "").strip()
        
        if (flat_name !="") and (rs_flat_name!=""):
            mapping_dict[flat_name] = rs_flat_name
    
    return mapping_dict


def extract_dictionary(llm_response):
    """Extracts the dictionary part from the LLM response string and converts it to a Python dictionary."""
    match = re.search(r'mapped_terms\s*=\s*({.*})', llm_response, re.DOTALL)
    
    if match:
        dict_str = match.group(1)
        dict_str = re.sub(r'MappedTerm\((.*?)\)', r'{\1}', dict_str)
        dict_str = re.sub(r'(\w+)=', r'"\1":', dict_str)
        dict_str = dict_str.replace("'", '"')

        try:
            return json.loads(dict_str) 
        except json.JSONDecodeError as e:
            print("JSON decoding failed:", e)
            return None

    return None

# Initialize Smartmapper
a = Smartmapper(base_path="", company_id="Pranjay")
a.import_configs()

# Define directories
files_dir = "./files"
output_dir = "./output"
mapped_dir = "./mappertesting"
os.makedirs(output_dir, exist_ok=True)

# Get list of files
files = [f for f in os.listdir(files_dir) if f.endswith((".csv", ".xlsx", ".xls"))]

# Mapping dictionary
mapping_dict = {
    "positions_20230929_16_46_1700446206284_Result": "Consumer_GS_map",
    "onethousandloans_20240801": "00_WL_Demo",
    "JPMMT_2024_3": "BBG",
    "mlr_data_riskspan": "LockReport_New",
    "constellation_sample_tape_20240408": "AO_New",
    "SampleTape-4-8-2024-1": "BW_New",
    "Bid_Tape_No_NPI_2024-04-03_55mm": "HomeExpress_New",
    "Portfolio_Sample_1000": "MetLife_Sample",
    "tape2_loan_v2": "Rocktop_Map_tape2",
    "SG_RiskSpan": "SG_NQM_Map",
    "SGCP Recent Non-QMProduction": "modtest",
    "BRAVO 2023-NQM8 Investor Tape_11.27.23": "SG_PIMCO_Map",
    "200MM Tape": "SG_ACRA_Map",
    "SampleTape-4-8-2024-2": "AO_New",
    "SampleTape-4-8-2024-3": "HomeExpress_New",
    "Bid_Tape_No_NPI_2024-02-23_v2": "HomeExpress_New"
}

tot_correct={"AMORT_Type":"Amortization Type",
             "IO PERIOD":"Interest Only Period in Months",
             "AMORTIZATION_TYPE":"Amortization Type",
             "DTI":"Original DTI",
             "MSA":"MSA Code",
             "PPPOpt":"Prepayment Penalty Indicator",
             }

results = []
incorrect_mappings_data = []  # List to store incorrect mappings

for file in files:
    file_name_without_ext = os.path.splitext(file)[0] 
    
    if file_name_without_ext in mapping_dict:
        file_path = os.path.join(files_dir, file)
        correct_map = os.path.join(mapped_dir, f"{mapping_dict[file_name_without_ext]}.json")
        dic = get_simple(correct_map)
        print(f"Processing: {file,correct_map}")

        for key in tot_correct:
            if key in dic:
                dic[key] = tot_correct[key]
        
        incorrect_mappings_count = 0
        
        a.load_file(file_path)
        start_time = time.time()

        try:
            response, cm = a.smartmap()
            mapped_terms = response["mapped_terms"]
        except Exception as e:
            print(f"Error processing {file}: {e}")
            incorrect_mappings_data.append({
                'file': file,
                'key': 'ERROR',
                'response': str(e),
                'correct_mapping': 'N/A',
                'confidence': 0
            })
            mapped_terms = {}
            response_data = "Error"
        end_time = time.time()

        time_taken = round(end_time - start_time, 2)
        
        correct_count = 0
        total_keys = 0

        for key, correct_mapping in dic.items():
            total_keys += 1
            
            if key not in mapped_terms:
                # error_msg = f"Key: {key}, Response: Missing, Correct: {correct_mapping}"
                # print(error_msg)
                # incorrect_mappings_data.append({
                #     'file': file,
                #     'key': key,
                #     'response': 'Missing',
                #     'correct_mapping': correct_mapping,
                #     'confidence': 0
                # })
                # incorrect_mappings_count += 1
                total_keys -= 1
                continue
                
            # Get the mapped term object from the response
            mapped_term_obj = mapped_terms[key]
            
            # Extract the mapped value and confidence score
            if isinstance(mapped_term_obj, dict):
                mapped_value = mapped_term_obj.get('mt', '')
                confidence = mapped_term_obj.get('ct', 0)
            else:
                # Fallback for unexpected structure
                mapped_value = str(mapped_term_obj)
                confidence = 0
                
            if mapped_value == correct_mapping:
                correct_count += 1
            else:
                error_msg = f"Key: {key}, Response: {mapped_value} (conf: {confidence:.2f}), Correct: {correct_mapping}"
                print(error_msg)
                incorrect_mappings_data.append({
                    'file': file,
                    'key': key,
                    'response': mapped_value,
                    'correct_mapping': correct_mapping,
                    'confidence': confidence
                })
                incorrect_mappings_count += 1

        accuracy = round((correct_count / total_keys) * 100, 2) if total_keys > 0 else 0
        print(f"Accuracy: {accuracy}%")
        
        results.append({
            "file": file,
            "response": str(response)[:1000],  # Truncate to avoid huge JSON
            "accuracy": accuracy,
            "time_taken": time_taken,
            "incorrect_mappings_count": incorrect_mappings_count,
            "total_keys": total_keys,
            "correct_count": correct_count,
            "bert_load_time": timing_info['bert_load_time'],
            "embedding_generation_time": timing_info['embedding_generation_time'],
            "llm_streaming_time": time_taken - timing_info['embedding_generation_time']  # Approximate LLM time
        })
        
        # Reset embedding generation time for next file
        timing_info['embedding_generation_time'] = 0
        
        print(f"Processed {file} in {time_taken} seconds")
        print(f"BERT load time: {timing_info['bert_load_time']:.2f} seconds")
        print(f"Embedding generation time: {timing_info['embedding_generation_time']:.2f} seconds")
        print(f"LLM streaming time: {time_taken - timing_info['embedding_generation_time']:.2f} seconds")
    else:
        print(f"No mapping found for: {file}")
        incorrect_mappings_data.append({
            'file': file,
            'key': 'N/A',
            'response': 'No mapping found',
            'correct_mapping': 'N/A',
            'confidence': 0
        })

# Save incorrect mappings to CSV file
incorrect_mappings_df = pd.DataFrame(incorrect_mappings_data)
incorrect_mappings_csv = os.path.join(output_dir, "incorrect_mappings_report.csv")
incorrect_mappings_df.to_csv(incorrect_mappings_csv, index=False)
print(f"Incorrect mappings saved to {incorrect_mappings_csv}")

# Save results to JSON file
output_filename = os.path.join(output_dir, "smartmapper_results_llm_best_2.json")
csv_file = os.path.join(output_dir, "result_llm_best_2.csv")

with open(output_filename, "w", encoding="utf-8") as f:
    json.dump(results, f, indent=4)

df = pd.DataFrame(results)
df.to_csv(csv_file, index=False)

print(f"Results saved to {output_filename}")