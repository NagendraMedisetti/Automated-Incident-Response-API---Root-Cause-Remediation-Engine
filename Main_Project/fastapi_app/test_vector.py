from utils.vector_search import find_remediation

query = "jwt token expired for user"
root, remediation = find_remediation(query)
print("Root Cause:", root)
print("Remediation:", remediation)
