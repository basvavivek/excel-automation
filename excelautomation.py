import pandas as pd
import openpyxl
import numpy as np
table=pd.read_excel("c:\\Users\\VIVEK\\Downloads\\python_excel_dirty_data_practice.xlsx")
print(table.shape)
print(table.head())
print(table.info())
print(table.describe())
print(table.isnull().sum())
print(table.dtypes)
print(table.columns)
print(table.drop_duplicates(inplace=True))
print(table.shape)
null_values=table.isnull().sum()
null_values.to_excel("c:\\Users\\VIVEK\\Downloads\\null_values.xlsx", index=False)
cleaned_table=table.dropna()
cleaned_table.to_excel("c:\\Users\\VIVEK\\Downloads\\cleaned_data.xlsx", index=False)
print(cleaned_table.shape)
print(cleaned_table.isnull().sum())