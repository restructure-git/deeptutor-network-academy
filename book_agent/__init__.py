"""book_agent: local, LLM-optional pipeline that assembles beginner-friendly,
illustrated Markdown books from an existing knowledge base.

This package is intentionally independent from the installed `deeptutor`
package: it only reads Markdown/YAML files from disk and (optionally) talks
to a local Ollama server over HTTP. It does not import DeepTutor internals.
"""

__version__ = "0.1.0"
