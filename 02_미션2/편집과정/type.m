#import <Cocoa/Cocoa.h>
int main(){ @autoreleasepool{
for(NSString *n in @[@"SemiBold",@"Medium"]){NSString *f=[NSHomeDirectory() stringByAppendingPathComponent:[NSString stringWithFormat:@"Library/Fonts/Pretendard-%@.otf",n]];CTFontManagerRegisterFontsForURL((__bridge CFURLRef)[NSURL fileURLWithPath:f],kCTFontManagerScopeProcess,NULL);}
NSArray *pairs=@[@[@"이 근처, 어디 가지?",@"この辺でどこ行こう？"],@[@"근처 맛집부터,",@"近くのおいしいお店から、"],@[@"많이 찾은 곳까지.",@"旅人に人気のスポットまで。"],@[@"지금 여기서, 다음 한 곳.",@"ここから、次の寄り道へ。"]];
int i=0;for(NSArray *p in pairs){
NSDictionary *a=@{NSFontAttributeName:[NSFont fontWithName:@"Pretendard-SemiBold" size:54],NSForegroundColorAttributeName:NSColor.whiteColor}, *b=@{NSFontAttributeName:[NSFont fontWithName:@"Pretendard-Medium" size:38],NSForegroundColorAttributeName:NSColor.whiteColor};
NSSize s=[p[0] sizeWithAttributes:a],t=[p[1] sizeWithAttributes:b]; int w=ceil(MAX(s.width,t.width))+48,h=ceil(s.height+t.height)+16;
NSBitmapImageRep *bm=[[NSBitmapImageRep alloc] initWithBitmapDataPlanes:NULL pixelsWide:w pixelsHigh:h bitsPerSample:8 samplesPerPixel:4 hasAlpha:YES isPlanar:NO colorSpaceName:NSDeviceRGBColorSpace bytesPerRow:0 bitsPerPixel:0];
[NSGraphicsContext saveGraphicsState];[NSGraphicsContext setCurrentContext:[NSGraphicsContext graphicsContextWithBitmapImageRep:bm]];
[[NSColor colorWithWhite:0 alpha:.67] setFill];NSRectFillUsingOperation(NSMakeRect(0,0,w,h),NSCompositingOperationCopy);
[p[0] drawAtPoint:NSMakePoint((w-s.width)/2,t.height+8) withAttributes:a];[p[1] drawAtPoint:NSMakePoint((w-t.width)/2,8) withAttributes:b];[NSGraphicsContext restoreGraphicsState];
[[bm representationUsingType:NSBitmapImageFileTypePNG properties:@{}] writeToFile:[NSString stringWithFormat:@"s%d.png",i++] atomically:YES];
}}}
