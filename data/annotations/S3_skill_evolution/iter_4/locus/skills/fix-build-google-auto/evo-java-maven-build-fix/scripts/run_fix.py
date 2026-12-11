"""End-to-end entry point for diagnosing and fixing Java Maven build failures.

This script orchestrates the full workflow:
1. Discover the build POM and JDK configuration
2. Run the build to observe errors
3. Diagnose root causes (tools.jar, encoding, dependencies)
4. Generate and apply patches
5. Re-run the build to verify
"""

import os
import sys
import json
from pathlib import Path

# Add utils to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from utils import (
    find_build_pom, get_java_home, check_tools_jar, find_jdk_versions,
    find_parent_pom_versions, find_local_parent_version, check_source_encoding,
    check_compiler_encoding_config, run_maven_build, parse_build_errors,
    diagnose_tools_jar_issue, diagnose_encoding_issue, diagnose_dependency_issue,
    generate_parent_version_patch, apply_patch, validate_patch
)


def diagnose_and_fix(repo_path, output_dir=None, java_home=None, verbose=True):
    """Main entry point: diagnose build failures and apply fixes.
    
    Args:
        repo_path: Path to the repository root.
        output_dir: Directory to write analysis and patch files. Defaults to
                    parent of repo_path.
        java_home: Optional JAVA_HOME to use for the build.
        verbose: Whether to print progress messages.
    
    Returns:
        Dictionary with diagnostic results and fix information.
    """
    if output_dir is None:
        output_dir = os.path.dirname(os.path.abspath(repo_path))
    
    results = {
        'repo_path': repo_path,
        'build_pom': None,
        'java_home': java_home or get_java_home(),
        'jdk_versions': [],
        'tools_jar_available': False,
        'parent_versions': [],
        'local_parent_version': None,
        'non_ascii_files': [],
        'build_output': '',
        'errors': [],
        'diagnosis': [],
        'patches_applied': [],
        'build_success': False,
    }
    
    def log(msg):
        if verbose:
            print(f"[diagnose] {msg}")
    
    # Step 1: Discover build POM
    build_pom = find_build_pom(repo_path)
    results['build_pom'] = build_pom
    log(f"Build POM: {build_pom}")
    
    # Step 2: Discover JDK versions
    jdk_versions = find_jdk_versions()
    results['jdk_versions'] = jdk_versions
    log(f"Available JDKs: {jdk_versions}")
    
    # Step 3: Check tools.jar for current JDK
    current_jh = results['java_home']
    results['tools_jar_available'] = check_tools_jar(current_jh)
    log(f"tools.jar available: {results['tools_jar_available']}")
    
    # Step 4: Find parent POM versions
    parent_versions = find_parent_pom_versions(repo_path)
    results['parent_versions'] = parent_versions
    local_parent_version = find_local_parent_version(repo_path)
    results['local_parent_version'] = local_parent_version
    log(f"Parent versions: {parent_versions}")
    log(f"Local parent version: {local_parent_version}")
    
    # Step 5: Check for non-ASCII files
    non_ascii_files = check_source_encoding(repo_path)
    results['non_ascii_files'] = non_ascii_files
    log(f"Non-ASCII files: {len(non_ascii_files)}")
    
    # Step 6: Run the build to observe errors
    if build_pom:
        build_result = run_maven_build(repo_path, build_pom, java_home)
        results['build_output'] = build_result['stdout'] + build_result['stderr']
        results['build_success'] = build_result['success']
        results['errors'] = parse_build_errors(results['build_output'])
        log(f"Build success: {build_result['success']}")
        log(f"Errors found: {len(results['errors'])}")
    
    # Step 7: Diagnose issues
    output = results['build_output']
    
    if diagnose_tools_jar_issue(output):
        results['diagnosis'].append('tools_jar_incompatibility')
        log("Diagnosis: tools.jar incompatibility")
    
    if diagnose_encoding_issue(output):
        results['diagnosis'].append('encoding_mismatch')
        log("Diagnosis: encoding mismatch")
    
    if diagnose_dependency_issue(output):
        results['diagnosis'].append('dependency_resolution')
        log("Diagnosis: dependency resolution issue")
    
    # Step 8: Generate and apply fixes
    if local_parent_version:
        # Fix 1: Update parent versions to match local parent
        mismatched = [(p, a, v) for p, a, v in parent_versions if v != local_parent_version]
        if mismatched:
            patch_content = generate_parent_version_patch(repo_path, mismatched, local_parent_version)
            if patch_content:
                patch_file = os.path.join(output_dir, 'patch_1.diff')
                with open(patch_file, 'w') as f:
                    f.write(patch_content)
                if validate_patch(repo_path, patch_content):
                    if apply_patch(repo_path, patch_content):
                        results['patches_applied'].append(patch_file)
                        log(f"Applied: {patch_file}")
    
    # Fix 2: Add encoding to in-memory compiler calls in test files
    if 'encoding_mismatch' in results['diagnosis']:
        for root, dirs, files in os.walk(repo_path):
            dirs[:] = [d for d in dirs if d not in ['.git', 'target']]
            for f in files:
                if f.endswith('.java'):
                    filepath = os.path.join(root, f)
                    try:
                        with open(filepath, 'r') as fh:
                            content = fh.read()
                        # Look for getTask calls without -encoding
                        if 'getTask' in content and 'ImmutableList.of' in content:
                            if '-encoding' not in content:
                                # Check if it's an in-memory compilation (forSourceLines)
                                if 'forSourceLines' in content or 'JavaFileObject' in content:
                                    old_content = content
                                    # Add -encoding UTF-8 to compiler options
                                    # Pattern: ImmutableList.of("-d", ...)
                                    import re
                                    new_content = re.sub(
                                        r'ImmutableList\.of\("-d",\s*([^)]+)\)',
                                        r'ImmutableList.of("-d", \1, "-encoding", "UTF-8")',
                                        content
                                    )
                                    if new_content != old_content:
                                        patch_file = os.path.join(output_dir, f'patch_encoding_{f}.diff')
                                        # Generate diff
                                        import difflib
                                        diff = list(difflib.unified_diff(
                                            old_content.splitlines(True),
                                            new_content.splitlines(True),
                                            fromfile=f'a/{os.path.relpath(filepath, repo_path)}',
                                            tofile=f'b/{os.path.relpath(filepath, repo_path)}'
                                        ))
                                        with open(patch_file, 'w') as pf:
                                            pf.writelines(diff)
                                        if validate_patch(repo_path, ''.join(diff)):
                                            with open(filepath, 'w') as fh:
                                                fh.write(new_content)
                                            results['patches_applied'].append(patch_file)
                                            log(f"Applied encoding fix to: {filepath}")
                    except Exception as e:
                        pass
    
    # Fix 3: Fix functional IT POM encoding and dependencies
    if 'encoding_mismatch' in results['diagnosis'] or 'dependency_resolution' in results['diagnosis']:
        # Check integration test POMs
        it_base = os.path.join(repo_path, 'value', 'src', 'it')
        if os.path.exists(it_base):
            for it_name in os.listdir(it_base):
                it_pom = os.path.join(it_base, it_name, 'pom.xml')
                if os.path.exists(it_pom):
                    try:
                        with open(it_pom, 'r') as fh:
                            content = fh.read()
                        modified = False
                        new_content = content
                        
                        # Add encoding if missing
                        if 'project.build.sourceEncoding' not in new_content:
                            new_content = new_content.replace(
                                '  <dependencies>',
                                '  <properties>\n    <project.build.sourceEncoding>UTF-8</project.build.sourceEncoding>\n  </properties>\n  <dependencies>'
                            )
                            modified = True
                        
                        # Add encoding to compiler config
                        if '<encoding>' not in new_content and '<compilerArgument>' in new_content:
                            new_content = new_content.replace(
                                '<compilerArgument>',
                                '<encoding>UTF-8</encoding>\n          <compilerArgument>'
                            )
                            modified = True
                        
                        # Add Guava dependency if MoreObjects is used but Guava is missing
                        if 'MoreObjects' in content and '<artifactId>guava</artifactId>' not in new_content:
                            new_content = new_content.replace(
                                '</dependency>\n    <dependency>\n      <groupId>com.google.code.findbugs</groupId>',
                                '</dependency>\n    <dependency>\n      <groupId>com.google.guava</groupId>\n      <artifactId>guava</artifactId>\n      <version>18.0</version>\n    </dependency>\n    <dependency>\n      <groupId>com.google.code.findbugs</groupId>'
                            )
                            modified = True
                        
                        if modified:
                            import difflib
                            diff = list(difflib.unified_diff(
                                content.splitlines(True),
                                new_content.splitlines(True),
                                fromfile=f'a/{os.path.relpath(it_pom, repo_path)}',
                                tofile=f'b/{os.path.relpath(it_pom, repo_path)}'
                            ))
                            patch_file = os.path.join(output_dir, f'patch_it_{it_name}.diff')
                            with open(patch_file, 'w') as pf:
                                pf.writelines(diff)
                            if validate_patch(repo_path, ''.join(diff)):
                                with open(it_pom, 'w') as fh:
                                    fh.write(new_content)
                                results['patches_applied'].append(patch_file)
                                log(f"Applied IT fix to: {it_pom}")
                    except Exception as e:
                        pass
    
    # Step 9: Re-run build to verify
    if results['patches_applied'] and build_pom:
        build_result = run_maven_build(repo_path, build_pom, java_home)
        results['build_output'] = build_result['stdout'] + build_result['stderr']
        results['build_success'] = build_result['success']
        results['errors'] = parse_build_errors(results['build_output'])
        log(f"Post-fix build success: {build_result['success']}")
    
    # Step 10: Write analysis file
    analysis_file = os.path.join(output_dir, 'failed_reasons.txt')
    with open(analysis_file, 'w') as f:
        f.write(f"Build Failure Analysis\n")
        f.write(f"{'='*50}\n\n")
        f.write(f"Repository: {repo_path}\n")
        f.write(f"Build POM: {build_pom}\n")
        f.write(f"JAVA_HOME: {results['java_home']}\n\n")
        f.write(f"Diagnosis:\n")
        for d in results['diagnosis']:
            f.write(f"  - {d}\n")
        f.write(f"\nErrors:\n")
        for e in results['errors'][:20]:
            f.write(f"  {e}\n")
        f.write(f"\nPatches Applied:\n")
        for p in results['patches_applied']:
            f.write(f"  - {p}\n")
        f.write(f"\nBuild Success: {results['build_success']}\n")
    
    log(f"Analysis written to: {analysis_file}")
    
    return results


def validate_fix(repo_path, output_dir=None, java_home=None):
    """Validate that the build passes after fixes.
    
    Args:
        repo_path: Path to the repository root.
        output_dir: Directory containing analysis files.
        java_home: Optional JAVA_HOME to use.
    
    Returns:
        True if build passes.
    """
    build_pom = find_build_pom(repo_path)
    if not build_pom:
        return False
    
    build_result = run_maven_build(repo_path, build_pom, java_home)
    return build_result['success']


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Usage: python run_fix.py <repo_path> [java_home]")
        print("  repo_path: Path to the repository root")
        print("  java_home: Optional JAVA_HOME (default: auto-detect)")
        sys.exit(1)
    
    repo_path = sys.argv[1]
    java_home = sys.argv[2] if len(sys.argv) > 2 else None
    
    results = diagnose_and_fix(repo_path, java_home=java_home)
    
    print(f"\n=== Results ===")
    print(f"Build Success: {results['build_success']}")
    print(f"Diagnosis: {results['diagnosis']}")
    print(f"Patches Applied: {results['patches_applied']}")
    print(f"Remaining Errors: {len(results['errors'])}")
    
    sys.exit(0 if results['build_success'] else 1)
