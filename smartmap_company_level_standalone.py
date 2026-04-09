"""
smartmap_company_level_standalone.py
local env:   source /DATAPREP/local/FUNNEL/FUNNEL_env/bin/activate

"""

import sys
import json
import pandas as pd
import smartmap_company_level as scl
from os import getcwd
sys.path.append("/apps/vendor/Python/runtime/")


if __name__ == "__main__":

    ETL_BASE_DIR = getcwd()
    if len(sys.argv) > 1:
        incomingQuery = sys.argv[1]

    else:
        #incomingQuery = "/home/jryan/pile_o_files/Revolver_Data.csv"
        #incomingQuery = "/home/jryan/pile_o_files/centralizedConfig_test_data.csv"
        #incomingQuery = "/home/jryan/pile_o_files/CommunityFinance_Sezzle_Tapes_Edge_Upload.csv"
        incomingQuery = "test.csv"

    companyID = "150000"

    print("incomingQuery: " + incomingQuery)
    print("ETL_BASE_DIR: " + ETL_BASE_DIR)
    print("companyID: " + companyID)
    resultString = scl.smap(ETL_BASE_DIR, incomingQuery, companyID, standalone=True, use_map_history=False, threshold=85, unmapped_qc=True, test=True)

    result = json.loads(resultString)
    header_map_pairs = [e['Name']+', '+e['Predicted'] for e in result['response']]
    header_map_pairs.sort()
    for pair in header_map_pairs:
        print(pair)
    
    print("Yo")

    df = pd.read_csv(incomingQuery, nrows=1)
    mapped = []
    unmapped = []
    for col in df.columns:
        if col in resultString:
            mapped.append(col)
        else:
            unmapped.append(col)

    print("\nMAPPED")
    print(mapped)
    print(len(mapped))
    print("\nUNMAPPED")
    print(unmapped)
    print(len(unmapped))
    print(resultString)
