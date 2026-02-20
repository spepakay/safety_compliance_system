# Merge Instructions - Food Inspection Pipeline Feature

## Branch Information
- **Feature Branch**: `feature/food-inspection-pipeline`
- **Target Branch**: `main`
- **Status**: Ready for merge after review

## Pre-Merge Checklist

- [x] All code committed
- [x] All tests pass (static analysis)
- [x] Documentation complete
- [x] Git history clean
- [ ] Code review completed
- [ ] Runtime tests passed (optional, requires video input)

## Merge Commands

### Option 1: Merge (Recommended)
```bash
# Switch to main branch
git checkout main

# Pull latest changes
git pull origin main

# Merge feature branch
git merge feature/food-inspection-pipeline

# Push to remote
git push origin main
```

### Option 2: Merge with Squash
```bash
# Switch to main branch
git checkout main

# Pull latest changes
git pull origin main

# Merge with squash (combines all commits into one)
git merge --squash feature/food-inspection-pipeline
git commit -m "feat: Add food inspection pipeline with hand, food, and glove detection"

# Push to remote
git push origin main
```

### Option 3: Create Pull Request (If using remote repository)
```bash
# Push feature branch to remote
git push origin feature/food-inspection-pipeline

# Create pull request on GitHub/GitLab
# Review and merge through web interface
```

## Post-Merge Steps

1. **Install Dependencies**:
   ```bash
   pip install mediapipe==0.10.7
   # Note: See DEPENDENCY_NOTES.md for compatibility issues
   ```

2. **Verify Installation**:
   ```bash
   python -c "from edge.detectors.hand_detector import HandDetector; print('OK')"
   python -c "from edge.detectors.food_detector import FoodDetector; print('OK')"
   python -c "from edge.detectors.glove_detector import GloveDetector; print('OK')"
   ```

3. **Test Pipelines** (optional, requires video input):
   ```bash
   python tests/test_pipelines.py --pipeline both --duration 30
   ```

4. **Update Documentation** (if needed):
   - Review FOOD_INSPECTION_PIPELINE.md
   - Update README.md if needed
   - Update deployment guides

## Rollback Instructions

If issues are found after merge:

```bash
# Revert the merge commit
git revert -m 1 <merge-commit-hash>

# Or reset to before merge (destructive)
git reset --hard <commit-before-merge>
```

## Files Added/Modified Summary

- **New Files**: 11 (detectors, configs, tests, docs)
- **Modified Files**: 6 (main.py, rule_engine, configs, requirements)
- **Total Changes**: 6,028 insertions, 38 deletions

## Documentation

- `FOOD_INSPECTION_PIPELINE.md` - Complete feature documentation
- `DEPENDENCY_NOTES.md` - Dependency compatibility notes
- `IMPLEMENTATION_SUMMARY.md` - Implementation details
- `TESTING_RESULTS.md` - Test status and results

## Support

For issues or questions:
1. Check DEPENDENCY_NOTES.md for known issues
2. Review FOOD_INSPECTION_PIPELINE.md for usage
3. Check TESTING_RESULTS.md for test status
