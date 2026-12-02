#!/bin/bash
# Quick Reference: Conversion Error Recovery on HPC3
# 
# Error: "different inputs or conversion options in .inprogress"
# 
# This card shows the fastest recovery path for this error.

set -u

cat << 'EOF'
╔════════════════════════════════════════════════════════════════╗
║           CONVERSION ERROR - QUICK REFERENCE CARD              ║
╚════════════════════════════════════════════════════════════════╝

ERROR:
  convert_uavflow.py: error: different inputs or conversion 
  options in /path/to/dataset.inprogress; choose another output

CAUSE:
  Stale .inprogress marker from interrupted previous conversion

RECOVERY (Choose one):

┌─ OPTION 1: Clean up and retry (Recommended) ─────────────────┐
│                                                                │
│  rm -rf $BASE/lerobot/local/uavflow.inprogress               │
│  sbatch hpc3_version/convert.sbatch \                        │
│    --input $BASE/raw \                                       │
│    --output $BASE/lerobot/local/uavflow                      │
│                                                                │
│  Use this if: You want to restart with same parameters       │
└────────────────────────────────────────────────────────────────┘

┌─ OPTION 2: Use different output path ──────────────────────────┐
│                                                                │
│  sbatch hpc3_version/convert.sbatch \                        │
│    --input $BASE/raw \                                       │
│    --output $BASE/lerobot/local/uavflow-retry-2             │
│                                                                │
│  Use this if: Original output has corrupted files            │
└────────────────────────────────────────────────────────────────┘

DIAGNOSIS:
  
  Check conversion status anytime:
  
    cd hpc3_version
    bash check_conversion_status.sh $BASE/lerobot/local/uavflow
  
  This tells you:
    ✅ COMPLETE - Finished successfully (use for training)
    ⏳ IN PROGRESS - Running or interrupted (clean if stale)
    ❌ NOT STARTED - Ready to convert
    ⚠️  INCOMPLETE - Partial files exist (remove and retry)

PREVENTION:

  1. Use consistent --input for same --output directory
  2. If parameters change, use new --output path
  3. Check status before resubmitting: bash check_conversion_status.sh ...
  4. Use enhanced convert.sbatch (has built-in checks)

FILES TO REFERENCE:

  README.md
    → Troubleshooting section: Conversion error details
  
  hpc3_version/README.md
    → Common Issues section: Quick reference
  
  hpc3_version/convert.sbatch
    → Enhanced with pre-conversion checks
  
  hpc3_version/check_conversion_status.sh
    → Diagnostic tool for any output path

═════════════════════════════════════════════════════════════════
EOF
