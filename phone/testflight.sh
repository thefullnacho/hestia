#!/bin/sh
# Archive the app and send it to App Store Connect for TestFlight. Archives and signs with the
# team in Local.xcconfig and the Apple account signed in to Xcode, whose role can use the team's
# cloud-managed distribution certificate. With secrets/appstore.env (template
# deploy/appstore.env.example) the upload goes through altool with an App Store Connect API key;
# without it, through Xcode's account. The key only uploads, so App Manager is enough: signing
# with it would need an Admin key.
#   ./testflight.sh            archive and upload
#   ./testflight.sh --export   archive and export the .ipa to build/export, no upload
# The build number is the time of the archive (20261207.1530), so every upload is higher than
# the last without a commit; the version people see stays MARKETING_VERSION.
set -eu
cd "$(dirname "$0")"

upload=yes
[ "${1:-}" = "--export" ] && upload=no

[ -d Frameworks/llama.xcframework ] || { echo "llama.xcframework missing: run ./fetch-llama.sh" >&2; exit 1; }

# An API key, if there is one: its values stay in the environment of this script, never printed
key=no
if [ -f ../secrets/appstore.env ]; then
    . ../secrets/appstore.env
    case "$ASC_KEY_FILE" in /*) ;; *) ASC_KEY_FILE="$(cd ../secrets && pwd)/$ASC_KEY_FILE" ;; esac
    [ -f "$ASC_KEY_FILE" ] || { echo "secrets/appstore.env names a key file that is not there" >&2; exit 1; }
    key=yes
fi

# Xcode uploads during the export only when there is no key; with one, export then altool
destination=export
[ "$upload" = yes ] && [ "$key" = no ] && destination=upload

build=$(date +%Y%m%d.%H%M)
archive=build/Hestia.xcarchive
rm -rf "$archive" build/export
mkdir -p build

cat > build/ExportOptions.plist <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
	<key>method</key><string>app-store-connect</string>
	<key>destination</key><string>$destination</string>
	<key>signingStyle</key><string>automatic</string>
	<key>manageAppVersionAndBuildNumber</key><false/>
	<key>uploadSymbols</key><true/>
</dict>
</plist>
PLIST

echo "archiving build $build"
xcodebuild -project Hestia.xcodeproj -scheme Hestia -configuration Release \
    -destination 'generic/platform=iOS' -archivePath "$archive" \
    -allowProvisioningUpdates CURRENT_PROJECT_VERSION="$build" -quiet archive

echo "app size: $(du -sh "$archive/Products/Applications/Hestia.app" | cut -f1)"
xcodebuild -exportArchive -archivePath "$archive" -exportPath build/export \
    -exportOptionsPlist build/ExportOptions.plist -allowProvisioningUpdates -quiet

if [ "$upload" = no ]; then
    ls -la build/export
    exit 0
fi
if [ "$key" = yes ]; then
    echo "uploading with the App Store Connect API key"
    xcrun altool --upload-app -f build/export/Hestia.ipa -t ios \
        --api-key "$ASC_KEY_ID" --api-issuer "$ASC_ISSUER_ID" --p8-file-path "$ASC_KEY_FILE"
fi
echo "uploaded build $build; TestFlight shows it after Apple processes it (often 10 to 30 minutes)"
