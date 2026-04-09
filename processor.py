
import pandas as pd
import collections
import json
import math

filename = "support/RS_FIELDS_TEST_ENUMERATIONS.csv"

df = pd.read_csv(filename)

d = dict()
cols = df.columns.tolist()

for i in range(df.shape[1]):
    if i % 2 == 0:
        e = collections.defaultdict(list)
        header = cols[i]
        wb_header = cols[i+1]
        for j in range(df.shape[0]):
            enum = df[header][j]
            wb = df[wb_header][j]

            if str(enum) == "nan" or str(wb) == "nan":
                continue

            wb_list = wb.split(",")

            e[enum] = wb_list

        d[header] = e

with open("support/enum_wb.json", "w") as fp:
    json.dump(d, fp, indent=1)
