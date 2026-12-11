import os
import shutil
import sys

ASSETS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'assets')

def build_output(input_data_dir, output_dir, d3_js_path):
    """Build the complete web app output directory.
    
    Args:
        input_data_dir: Path to directory containing stock-descriptions.csv and indiv-stock/
        output_dir: Path to output directory (will be created if not exists)
        d3_js_path: Path to d3.v6.min.js file
    """
    # Create output structure
    os.makedirs(os.path.join(output_dir, 'js'), exist_ok=True)
    os.makedirs(os.path.join(output_dir, 'css'), exist_ok=True)
    os.makedirs(os.path.join(output_dir, 'data'), exist_ok=True)
    os.makedirs(os.path.join(output_dir, 'data', 'indiv-stock'), exist_ok=True)
    
    # Copy D3 library
    shutil.copy2(d3_js_path, os.path.join(output_dir, 'js', 'd3.v6.min.js'))
    
    # Copy visualization.js
    shutil.copy2(os.path.join(ASSETS_DIR, 'visualization.js'), os.path.join(output_dir, 'js', 'visualization.js'))
    
    # Copy style.css
    shutil.copy2(os.path.join(ASSETS_DIR, 'style.css'), os.path.join(output_dir, 'css', 'style.css'))
    
    # Copy index.html
    shutil.copy2(os.path.join(ASSETS_DIR, 'index.html'), os.path.join(output_dir, 'index.html'))
    
    # Copy stock-descriptions.csv
    csv_path = os.path.join(input_data_dir, 'stock-descriptions.csv')
    shutil.copy2(csv_path, os.path.join(output_dir, 'data', 'stock-descriptions.csv'))
    
    # Copy indiv-stock directory
    indiv_src = os.path.join(input_data_dir, 'indiv-stock')
    indiv_dst = os.path.join(output_dir, 'data', 'indiv-stock')
    if os.path.exists(indiv_src):
        for f in os.listdir(indiv_src):
            if f.endswith('.csv'):
                shutil.copy2(os.path.join(indiv_src, f), os.path.join(indiv_dst, f))
    
    print(f"Build complete: {output_dir}")
    return output_dir

def validate_output(output_dir):
    """Validate that all required files exist in the output directory."""
    required = [
        'index.html',
        'js/d3.v6.min.js',
        'js/visualization.js',
        'css/style.css',
        'data/stock-descriptions.csv',
        'data/indiv-stock/',
    ]
    errors = []
    for r in required:
        path = os.path.join(output_dir, r)
        if r.endswith('/'):
            if not os.path.isdir(path):
                errors.append(f"Missing directory: {r}")
            else:
                files = [f for f in os.listdir(path) if f.endswith('.csv')]
                if len(files) < 10:
                    errors.append(f"Expected >=10 CSV files in {r}, found {len(files)}")
        else:
            if not os.path.isfile(path):
                errors.append(f"Missing file: {r}")
    if errors:
        print("VALIDATION FAILED:")
        for e in errors:
            print(f"  - {e}")
        return False
    print("Validation passed: all required files present.")
    return True

if __name__ == '__main__':
    input_dir = sys.argv[1] if len(sys.argv) > 1 else '/root/data'
    output_dir = sys.argv[2] if len(sys.argv) > 2 else '/root/output'
    d3_path = sys.argv[3] if len(sys.argv) > 3 else '/tmp/test_d3.js'
    build_output(input_dir, output_dir, d3_path)
    validate_output(output_dir)
