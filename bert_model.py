from sentence_transformers import SentenceTransformer

# Download and cache the model
model = SentenceTransformer('all-MiniLM-L6-v2')

# Save it to a local directory
model.save('./model/local_miniLM')
