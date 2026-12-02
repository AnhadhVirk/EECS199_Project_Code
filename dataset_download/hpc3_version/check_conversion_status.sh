#!/bin/bash
# Check conversion status and diagnose common issues

set -u

if [[ $# -eq 0 ]]; then
    echo "Usage: $0 <output_directory>"
    echo ""
    echo "Examples:"
    echo "  $0 /pub/\$USER/uavflow/lerobot/local/uavflow"
    echo "  $0 /pub/\$USER/uavflow/lerobot/local/uavflow-pilot"
    exit 1
fi

OUTPUT_DIR=$(cd "$(dirname "$1")" 2>/dev/null && pwd -P)/$(basename "$1") || {
    echo "❌ Error: Cannot access $1"
    exit 1
}

INPROGRESS="${OUTPUT_DIR}.inprogress"
LOCK=".${OUTPUT_DIR##*/}.lock"
LOCK_PATH="${OUTPUT_DIR%/*}/$LOCK"

echo "═══════════════════════════════════════════════════════════"
echo "Conversion Status Check"
echo "═══════════════════════════════════════════════════════════"
echo ""
echo "Output path: $OUTPUT_DIR"
echo ""

# Check conversion state
if [[ -d "$OUTPUT_DIR" ]] && [[ -f "$OUTPUT_DIR/meta/info.json" ]] && [[ -f "$OUTPUT_DIR/conversion.json" ]]; then
    echo "✅ COMPLETE: Conversion finished successfully"
    echo "   Path: $OUTPUT_DIR"
    echo ""
    echo "Details:"
    echo "  Conversion manifest:"
    cat "$OUTPUT_DIR/conversion.json" | sed 's/^/    /'
    echo ""
elif [[ -d "$INPROGRESS" ]]; then
    echo "⏳ IN PROGRESS: Conversion is running or was interrupted"
    echo "   Path: $INPROGRESS"
    echo ""
    if [[ -f "$INPROGRESS/conversion.json" ]]; then
        echo "Conversion parameters (from previous attempt):"
        cat "$INPROGRESS/conversion.json" | sed 's/^/  /'
        echo ""
    fi
    
    # Check if lock is held
    if [[ -f "$LOCK_PATH" ]] && flock -n -x "$LOCK_PATH" >/dev/null 2>&1; then
        echo "⚠️  Stale .inprogress marker detected (no active lock)"
        echo ""
        echo "To recover, choose one option:"
        echo ""
        echo "Option 1: Clean up and retry with same parameters"
        echo "  rm -rf '$INPROGRESS'"
        echo "  sbatch convert.sbatch --input <input> --output '$OUTPUT_DIR'"
        echo ""
        echo "Option 2: Use different output path"
        echo "  sbatch convert.sbatch --input <input> --output '${OUTPUT_DIR}-retry'"
        echo ""
    else
        echo "🔒 Lock is held - conversion job may still be running"
        echo "   Lock: $LOCK_PATH"
        echo ""
        echo "To monitor progress, check:"
        echo "  squeue -u \$USER                    # Check job status"
        echo "  tail -f uavflow-*.log               # View job output"
        echo "  du -sh '$INPROGRESS'                # Check progress"
    fi
elif [[ -d "$OUTPUT_DIR" ]]; then
    echo "⚠️  INCOMPLETE: Output directory exists but conversion is incomplete"
    echo "   Path: $OUTPUT_DIR"
    echo ""
    echo "This usually means:"
    echo "  • Conversion started but was interrupted"
    echo "  • Files were partially written"
    echo ""
    echo "To fix, either:"
    echo "  1. Remove and retry: rm -rf '$OUTPUT_DIR' && sbatch convert.sbatch ..."
    echo "  2. Use different output path: sbatch convert.sbatch --output '${OUTPUT_DIR}-retry'"
    echo ""
else
    echo "❌ NOT STARTED: No conversion found"
    echo ""
    echo "To start conversion:"
    echo "  sbatch convert.sbatch \\"
    echo "    --input \$BASE/raw \\"
    echo "    --output '$OUTPUT_DIR'"
    echo ""
fi

echo "═══════════════════════════════════════════════════════════"
