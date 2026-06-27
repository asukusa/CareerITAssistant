import sys
import langfuse
from langfuse.decorators import observe
langfuse.observe = observe

# Совместимость для Langfuse SDK v2 и LangChain v1.x (где langchain.callbacks переехали в langchain-classic)
try:
    import langchain_classic
    import langchain_classic.callbacks
    import langchain_classic.callbacks.base
    import langchain_classic.schema
    import langchain_classic.schema.agent
    import langchain_classic.schema.document

    sys.modules['langchain.callbacks'] = langchain_classic.callbacks
    sys.modules['langchain.callbacks.base'] = langchain_classic.callbacks.base
    sys.modules['langchain.schema'] = langchain_classic.schema
    sys.modules['langchain.schema.agent'] = langchain_classic.schema.agent
    sys.modules['langchain.schema.document'] = langchain_classic.schema.document
except ImportError:
    pass
