"""Domain exceptions for Swanvik Document Flow Agent."""


class DocFlowError(Exception):
    """Base error for document flow failures."""


class UnauthorizedError(DocFlowError):
    """Raised when connector API key is missing or invalid."""


class ProviderError(DocFlowError):
    """Raised when Azure AI Foundry or Ollama classification fails."""


class SharePointError(DocFlowError):
    """Raised when filing into SharePoint fails."""


class DocumentStateError(DocFlowError):
    """Raised when an operation is invalid for the document's current status."""
