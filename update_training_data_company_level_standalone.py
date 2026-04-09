"""
update.py
"""

import smartmapper
import json
import pandas as pd
import logging
import datetime


def contains_valid_data(lst):
    for e in lst:
        if not e:
            return False
    return True


def create_retrain_data(base_path, conv_path):
    # Import rs header datatype mapping
    with open(base_path + "support/datatype_map.json") as f:
        dt_map = json.load(f)

    # Import conversion file
    with open(conv_path, encoding="ISO-8859-1") as f:
        conv = json.load(f)

    # Create training data
    header_data = []
    enum_data = []
    for field in conv["fields"]:
        try:
            rs_field = field["rsFlatName"]
            source_field = field["FlatName"]
            dt = dt_map[rs_field]

            if source_field:
                record = {
                    "Class": dt,
                    "RS Header": rs_field,
                    "Raw Header": source_field
                }
                header_data.append(record)

            is_enum = field["IsEnum"]
            flat_value = field["rsFlatValue"]
            if is_enum == "true" and flat_value and contains_valid_data(flat_value):
                enum_map = [fv.split("||") for fv in flat_value]
                for enum in enum_map:
                    enum_record = {
                        "RS Header": rs_field,
                        "Raw Enumeration": enum[1],
                        "RS Enumeration": enum[0]
                    }
                    enum_data.append(enum_record)

        except Exception as e:
            print(e)

    # Create DataFrame of training data
    header_df = pd.DataFrame.from_records(header_data)
    enum_df = pd.DataFrame.from_records(enum_data)
    return header_df, enum_df


def create_enum_dict(enum_df):
    enum_dict = enum_df.to_dict('records')
    enum_map = dict()
    for record in enum_dict:
        if record['RS Header'] in enum_map:
            enum_map[record['RS Header']][record['Raw Enumeration']] = record['RS Enumeration']
        else:
            enum_map[record['RS Header']] = {
                record['Raw Enumeration']: record['RS Enumeration']
            }
    return enum_map


def update(base_path, conv_path, company_id):
    # logging info
    logging.basicConfig(level=logging.INFO,
                        handlers=[
                            logging.FileHandler(base_path + "logs/update_training_data_company_level.log"),
                            logging.StreamHandler()
                        ])

    logging.info("UPDATE call at " + datetime.datetime.now().strftime("%d/%m/%Y %H:%M:%S"))

    # Initialize smartmapper object
    SM = smartmapper.Smartmapper(base_path, company_id)

    # Create feedback data
    header_feedback, enum_feedback = create_retrain_data(base_path, conv_path)
    header_feedback_dict = dict(header_feedback[['Raw Header', 'RS Header']].to_records(index=False))
    enum_feedback_dict = create_enum_dict(enum_feedback)

    # Update map history
    SM.update_map_history(header_feedback_dict, enum_feedback_dict)

    # Export updated data
    SM.export_map_history()

    return


if __name__ == "__main__":
    """    try:
        ETL_BASE_DIR = ""
        incomingQuery = "data/demotransform.json"
        companyID = "test_company_id"

        print("incomingQuery: " + incomingQuery)
        print("ETL_BASE_DIR: " + ETL_BASE_DIR)
        print("companyID: " + companyID)
        update(ETL_BASE_DIR, incomingQuery, companyID)
    except Exception as e:
        print(e)
   """
    ETL_BASE_DIR = ""
    incomingQuery = "data/afs_servicer_bare.json"
    companyID = "test_company_id"

    print("incomingQuery: " + incomingQuery)
    print("ETL_BASE_DIR: " + ETL_BASE_DIR)
    print("companyID: " + companyID)
    update(ETL_BASE_DIR, incomingQuery, companyID)
