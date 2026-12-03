"""Core domain model and configuration for the smart elevator dispatch system.

This package is the ``model`` layer (constitution, Principle III): immutable domain classes,
loading and validation of ``config.json`` against the frozen class contract, the project-owned
``runtime_config.json``, and the seeded, order-independent random values. The public API is
listed in ``specs/001-core-model-and-config/contracts/python-api.md``.
"""
