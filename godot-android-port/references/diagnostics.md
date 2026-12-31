# Failure isolation

Preserve the failing copy, input revision, phase, exit status, first error with context, device build and renderer. Do not publish raw logs; redact paths, personal data and credentials. Compare one variable at a time, retaining a fresh output directory and rollback point.

## Host or packaging

- Missing inventory: distinguish an empty cache from a changed tool. Check available space, selected cache and architecture. Use a new trusted cache, not an edited checksum or a disabled check. Offline rebuild needs every locked download; a hot cache does not test fresh extraction.
- Loader fails before the editor banner: inspect architecture, loader executable permission and `readelf -d` dependencies. Inspect actual initialized library paths in stderr. Keep Alpine Java and adb separate from the glibc editor. A version banner followed by a crash is a failure.
- Import error: start at the first parse/resource error, then verify exact filename case, UID sidecars, referenced files and disabled dependencies. Do not fix cascades before the first cause. If only a font warning remains, render a sample of the actual language on device.
- Build blocked: compare each phase's stdout, stderr and exit code. Unknown ERROR lines printed to stdout require review; stderr errors, script failures, mixed libraries and explicit failure markers block. A failed review can stop a command after the engine exits 0. No signed deliverable from that run.
- Export succeeds but APK fails: compare the actual APK contents to the source load paths. Confirm identity, ABI, installed package and signer before changing gameplay code. Avoid upgrades during testing. A missing adb daemon does not prove a rendering issue.

## Android symptoms

| Observation | First evidence | One reversible next test |
| --- | --- | --- |
| Immediate exit | Foreground package, exit reason and first process-specific exception | Run a minimal known-good scene on the same template |
| Splash never completes | Timed checkpoints around each autoload, first scene and level load | Substitute a small local test level and compare timing |
| Process alive, black, audio present | Active camera, viewport size, canvas layering, shader and renderer errors | Add one visible diagnostic overlay in the test copy |
| UI visible, world absent | Active camera, visibility masks, transforms, clipping and environment | Test a visible primitive in the intended viewport |
| Only one GPU fails | Device GPU, driver, renderer and startup log | Compare Mobile vs Compatibility in separate copies, noting unsupported shaders |
| Black after resume | Last lifecycle callback, scene/save state, renderer recovery | Repeat resume with one subsystem disabled and record the difference |
| Visible but no input | Active scene, overlay bounds, event ownership, focus and pause mode | Display the target action and state change in a test overlay |

Stop when the next change would remove required content, compromise permissions or alter gameplay without approval. A headless pass cannot test GPU rendering.

## Performance

Record the same scene, input path, device settings, renderer, resolution and test duration. Separate cold load from steady play. Measure frame times if available, not just a configured cap. A 60 Hz target is about 16.7 ms per frame; 30 Hz is about 33.3 ms. Check long frames and repeated warm runs. If unreliable, mark unmeasured.

Compare one reversible reduction in 3D render scale. Improvement suggests a GPU workload worth profiling; inspect shadows, transparency, overdraw, particles and post-processing. Otherwise profile script work, physics, spawning and draw calls. For memory growth compare identical scene cycles, texture import sizes and resources retained across transitions. Distinguish PSS from GPU memory. Never change physics ticks merely to improve a frame counter. Stop on heat warnings. Document regressions in text clarity, touch targeting, camera and movement.
