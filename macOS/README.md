# Harness² macOS Adaptation

This directory contains the macOS-specific adaptation of Harness², including:

- **Platform detection and environment configuration**
- **Local model management** (LM Studio / Ollama integration)
- **macOS-specific file system operations**
- **Native UI integration hooks** (Swift bridge, non-complete UI layer)

## Quick Start

```bash
# Check current status
harness2 status

# Switch models (memory-constrained: one at a time)
harness2 switch moe      # Qwen3.6 35B-A3B MLX (default, fast)
harness2 switch 27b      # Qwen3.8 27B MLX (dense, slower)
harness2 switch o64      # Qwen3.6 35B-MLX-64K (Ollama)

# Unload all models
harness2 unload

# Check development environment
harness2 check-env
```

## Project Structure

```
macOS/
├── harness2/          # Main package
│   ├── __init__.py    # Package entry point
│   ├── platform/      # Platform-specific modules
│   │   ├── __init__.py      # macOS detection, env check
│   │   └── model_manager.py # LM Studio / Ollama integration
│   ├── cli/           # CLI commands
│   │   └── __init__.py  # Main CLI entry point
│   ├── core/          # Core module wrappers (WIP)
│   └── substrate/     # Substrate adapters (WIP)
├── tests/             # Test suite (WIP)
├── pyproject.toml     # Package configuration
└── README.md          # This file
```

## Requirements

- macOS 12+ (Monterey or later)
- Python 3.12 or 3.13
- `llm` command at `~/.local/bin/llm`

## License

Apache-2.0 (same as upstream Harness²)
