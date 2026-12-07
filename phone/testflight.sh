#!/bin/sh
# Archive the app and send it to App Store Connect for TestFlight. Signs with the team in
# Local.xcconfig, authenticated by an App Store Connect API key when secrets/appstore.env exists
# (template deploy/appstore.env.example), else by the Apple account signed in to Xcode.
#   ./testflight.sh            archive and upload
#   ./testflight.sh --export   archive and export the .ipa to build/export, no upload
# The build number is the time of the archive (20261207.1530), so every upload is higher than
# the last without a commit; the version people see stays MARKETING_VERSION.
set -eu
cd "$(dirname "$0")"

destination=upload
[ "${1:-}" = "--export" ] && destination=export

[ -d Frameworks/llama.xcframework ] || { echo "llama.xcframework missing: run ./fetch-llama.sh" >&2; exit 1; }

# An API key, if there is one: its values stay in the environment of this script, never printed
auth=""
if [ -f ../secrets/appstore.env ]; then
    . ../secrets/appstore.env
    case "$ASC_KEY_FILE" in /*) ;; *) ASC_KEY_FILE="$(cd ../secrets && pwd)/$ASC_KEY_FILE" ;; esac
    [ -f "$ASC_KEY_FILE" ] || { echo "secrets/appstore.env names a key file that is not there" >&2; exit 1; }
    auth="-authenticationKeyPath $ASC_KEY_FILE -authenticationKeyID $ASC_KEY_ID -authenticationKeyIssuerID $ASC_ISSUER_ID"
    echo "authenticating with the App Store Connect API key"
fi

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
    -allowProvisioningUpdates $auth CURRENT_PROJECT_VERSION="$build" -quiet archive

echo "app size: $(du -sh "$archive/Products/Applications/Hestia.app" | cut -f1)"
xcodebuild -exportArchive -archivePath "$archive" -exportPath build/export \
    -exportOptionsPlist build/ExportOptions.plist -allowProvisioningUpdates $auth -quiet

if [ "$destination" = upload ]; then
    echo "uploaded build $build; TestFlight shows it after Apple processes it (often 10 to 30 minutes)"
else
    ls -la build/export
fi
