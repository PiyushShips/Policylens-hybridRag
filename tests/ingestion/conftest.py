import pytest

from policylens.ingestion.documents import set1_documents, set2_documents
from policylens.ingestion.read import read_documents


@pytest.fixture(scope="session")
def read_results():
    """Every PDF on this machine, read once for all the tests. Takes about 30 seconds."""
    documents = [d for d in set1_documents() + set2_documents() if d.path.exists()]
    return {result.document.doc_id: result for result in read_documents(documents)}
