// Altron keyboard backlight helper (private CoreBrightness API).
// kbd get            -> prints current brightness 0..1
// kbd set <0..1>     -> sets brightness
// kbd play <file>    -> reads "seconds level" lines from stdin-file and drives brightness in time
#import <Foundation/Foundation.h>
#import <dlfcn.h>

@interface KeyboardBrightnessClient : NSObject
- (NSArray *)copyKeyboardBacklightIDs;
- (float)brightnessForKeyboard:(unsigned long long)kid;
- (BOOL)setBrightness:(float)b forKeyboard:(unsigned long long)kid;
- (BOOL)setBrightness:(float)b fadeSpeed:(int)speed commit:(BOOL)commit forKeyboard:(unsigned long long)kid;
- (BOOL)isAutoBrightnessEnabledForKeyboard:(unsigned long long)kid;
- (BOOL)enableAutoBrightness:(BOOL)e forKeyboard:(unsigned long long)kid;
@end

int main(int argc, const char *argv[]) {
  @autoreleasepool {
    dlopen("/System/Library/PrivateFrameworks/CoreBrightness.framework/CoreBrightness", RTLD_NOW);
    Class C = NSClassFromString(@"KeyboardBrightnessClient");
    if (!C) { fprintf(stderr, "no KeyboardBrightnessClient\n"); return 2; }
    KeyboardBrightnessClient *c = [[C alloc] init];
    NSArray *ids = [c copyKeyboardBacklightIDs];
    if (ids.count == 0) { fprintf(stderr, "no keyboard backlight\n"); return 3; }
    unsigned long long kid = [ids[0] unsignedLongLongValue];
    NSString *cmd = argc > 1 ? @(argv[1]) : @"get";
    if ([cmd isEqualToString:@"get"]) {
      printf("%.3f auto=%d\n", [c brightnessForKeyboard:kid], [c isAutoBrightnessEnabledForKeyboard:kid]);
    } else if ([cmd isEqualToString:@"set"] && argc > 2) {
      [c setBrightness:atof(argv[2]) fadeSpeed:0 commit:NO forKeyboard:kid];
    } else if ([cmd isEqualToString:@"play"] && argc > 2) {
      float orig = [c brightnessForKeyboard:kid];
      BOOL wasAuto = [c isAutoBrightnessEnabledForKeyboard:kid];
      if (wasAuto) [c enableAutoBrightness:NO forKeyboard:kid];
      NSString *txt = [NSString stringWithContentsOfFile:@(argv[2]) encoding:NSUTF8StringEncoding error:nil];
      NSDate *t0 = [NSDate date];
      for (NSString *line in [txt componentsSeparatedByString:@"\n"]) {
        NSArray *p = [line componentsSeparatedByString:@" "];
        if (p.count < 2) continue;
        double at = [p[0] doubleValue]; float lv = [p[1] floatValue];
        double wait = at - [[NSDate date] timeIntervalSinceDate:t0];
        if (wait > 0) [NSThread sleepForTimeInterval:wait];
        [c setBrightness:lv fadeSpeed:0 commit:NO forKeyboard:kid];
      }
      [c setBrightness:orig fadeSpeed:0 commit:NO forKeyboard:kid];
      if (wasAuto) [c enableAutoBrightness:YES forKeyboard:kid];
    }
  }
  return 0;
}
