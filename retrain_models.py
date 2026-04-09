"""
retrain.py

This script can be called to update the k-RNN models used during smartmapping
given user-feedback data.
"""

import smartmapper
import logging
import datetime
import sys

def retrain(base_path):

    # logging info
    logging.basicConfig(level=logging.INFO,
                        handlers=[
                            logging.FileHandler(base_path + "logs/retrain_models.log"),
                            logging.StreamHandler()
                        ])

    logging.info("RETRAIN call at " + datetime.datetime.now().strftime("%d/%m/%Y %H:%M:%S"))

    #Initialize smartmapper object
    SM = smartmapper.Smartmapper()

    #Import original training data and map history
    SM.import_init_training_data(base_path + "support/trained_data/headers_mapped.csv")

    #Retrain moels
    SM.create_models()

    #Export models and labels
    SM.export_model(base_path + "support/models")
    SM.export_label(base_path + "support/labels.json")

    print("Successful retraining of rnn models")
    return

if __name__ == "__main__":

    ETL_BASE_DIR = sys.argv[1]

    try:
        retrain(ETL_BASE_DIR)
    except Exception as e:
        print(e)
